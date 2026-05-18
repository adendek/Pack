from django.shortcuts import render, redirect
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.contrib import messages
from django.core.files.storage import default_storage
from django.contrib.auth.mixins import LoginRequiredMixin
from .models import Dog, Affinity, UserRequest, ProcessedAffinity, ProcessedFootage, Query, TemplateFile, Video, AdsQuery, Footage, ContentSourceChoices
from .forms import SignupForm, UserRequestForm, UpdateQueryForm, UploadFileForm, UploadFootageForm, DogForm
from .utils.generic_utils import str_to_dict, create_media_file_structure
from loguru import logger
from django.http import FileResponse
import os
from django.views import View
from django.views.generic.edit import UpdateView, DeleteView, CreateView
from django.views.generic import ListView
from django.urls import reverse_lazy
from django.views import generic


class SignUpView(generic.CreateView):
    form_class = SignupForm
    success_url = reverse_lazy("login")
    template_name = "registration/signup.html"


def logout_view(request):
    logout(request)
    return redirect('login')

class HomeView(ListView):
    """
    Class-based view for the dashboard/home page.
    If authenticated, it lists only the dogs belonging to the current user.
    """
    model = Dog
    template_name = 'base/home.html'
    context_object_name = 'my_dogs'  # This is the variable name we will use in the HTML loop

    def get_queryset(self):
        # If the user is logged in, only fetch their dogs. Otherwise, return an empty list.
        if self.request.user.is_authenticated:
            return Dog.objects.filter(owner=self.request.user)
        return Dog.objects.none()


class DogCreateView(LoginRequiredMixin, CreateView):
    model = Dog
    form_class = DogForm
    template_name = 'base/add_dog.html'
    success_url = reverse_lazy('home')

    def form_valid(self, form):
        # Intercept the form submission to assign the current logged-in user as the owner
        form.instance.owner = self.request.user
        return super().form_valid(form)



class DogUpdateView(LoginRequiredMixin, UpdateView):
    """
    Class-based view to edit an existing dog profile.
    Requires authentication and checks ownership.
    """
    model = Dog
    form_class = DogForm
    template_name = 'base/edit_dog.html'
    success_url = reverse_lazy('home')

    def get_queryset(self):
        # SECURITY FIRST: Restricts the scope so users can ONLY edit dogs
        # that belong specifically to them. Everyone else gets a 404 page.
        return Dog.objects.filter(owner=self.request.user)



class UserDogsListView(LoginRequiredMixin, ListView):
    """
    Dedicated page to list and manage all dogs belonging to the logged-in user.
    """
    model = Dog
    template_name = 'base/user_dogs.html'
    context_object_name = 'my_dogs'

    def get_queryset(self):
        # Fetch only the dogs owned by the current user
        return Dog.objects.filter(owner=self.request.user)

@login_required(login_url="login")
def cart_view(request, query_params: str):
    form_class = UploadFileForm
    this_page = "cart"
    next_page = "slots"
    next_page_skip = "ads"
    query_params_dict = str_to_dict(query_params)
    affinities = ProcessedAffinity.objects.filter(pk__in=query_params_dict["affinities"]).order_by("priority")
    footages = ProcessedFootage.objects.filter(affinity__in=affinities).filter(was_selected=True)
    user_request_id = affinities[0].user_request.id

    def _save_template(request, form):
        f = request.FILES["video_template"]
        file_upload_obj = form.save(commit=False)
        logger.info(f"Saving template {file_upload_obj.pk} to local filesystem.")
        template_path_local = default_storage.save(os.path.join('media/templates', f.name), f)
        thumbnail_path_local = os.path.splitext(template_path_local)[0] + '_thumbnail.mp4'

        logger.info(f"Loading template {file_upload_obj.pk}.")
        template = load_template(template_path_local)
        logger.info(f"Saving thumbnail video of template {file_upload_obj.pk}.")
        save_video(template, save_path=thumbnail_path_local)  # to a smaller mp4 thumbnail file
        logger.info(f"Detecting slots and size of template {file_upload_obj.pk}.")
        res = detect_slots_and_size(template)
        slots = res["slots"]
        width, height = res["size"]
        file_upload_obj.user_request = UserRequest.objects.get(pk=user_request_id)
        file_upload_obj.path = template_path_local
        file_upload_obj.thumbnail_path = thumbnail_path_local
        file_upload_obj.added_by = request.user
        file_upload_obj.slots = slots
        file_upload_obj.width = width
        file_upload_obj.height = height
        file_upload_obj.save()

        logger.info(f"Moving template {file_upload_obj.pk} to Azure Blob Storage.")
        template_path = os.path.join('media/templates', f'{file_upload_obj.pk}_{f.name}')
        thumbnail_path = os.path.splitext(template_path)[0] + '_thumbnail.mp4'
        storage.move_local_file_to_blob(template_path_local, template_path)
        storage.move_local_file_to_blob(thumbnail_path_local, thumbnail_path)
        file_upload_obj.path = template_path
        file_upload_obj.thumbnail_path = thumbnail_path
        file_upload_obj.save()

        return file_upload_obj.pk

    def _build_default_ads_query(template_id):
        template = TemplateFile.objects.get(pk=template_id)
        nmax_results = calc_nmax(affinities=affinities, nslots=len(template.slots))
        ads_query = AdsQuery.objects.create(
            template=template,
            width=int(template.width / 3),
            height=int(template.height / 3),
            aff_nmax=nmax_results["nmax"],
            user_request=UserRequest.objects.get(pk=user_request_id),
            slots=template.slots
        )
        ads_query.save()
        return ads_query.pk

    if request.method == "POST":
        logger.info("Updating selected videos")
        selected_footages = update_footage_selection(footages, request)
        logger.info(f"Number of videos in the cart: {len(selected_footages)}")

        form = form_class(request.POST, request.FILES)
        if form.is_valid():
            if "video_template" in request.FILES:
                template_id = _save_template(request, form)
                update = 1
            else:
                template_id = request.POST.get("selected_template")
                update = 0

            footages = ProcessedFootage.objects.filter(pk__in=selected_footages)
            if len(footages.filter(footage__content_type=2)) > 0:
                messages.error(request,
                               'If you want to continue, please remove image content from the selected assets.')
                return redirect(this_page, query_params={"affinities": [aff.id for aff in affinities]})
            if "detect-slots-btn" in request.POST:
                query_params = {"affinities": [aff.id for aff in affinities],
                                "footages": selected_footages, "template_id": template_id,
                                "user_request_id": user_request_id, "update": update}
                return redirect(next_page, query_params=query_params)
            elif "skip-btn" in request.POST:
                ads_query_id = _build_default_ads_query(template_id)
                query_params = {"ads_query_id": ads_query_id,
                                "footages": selected_footages,
                                "user_request_id": user_request_id}
                return redirect(next_page_skip, query_params=query_params)

    footage_sas_urls = {footage.footage.id: storage.generate_sas_url(footage.footage.path)
                        for footage in footages if not footage.footage.thumbnail}
    stock_dict = {key: value[0] for key, value in dict(ContentSourceChoices.choices).items()}

    reusable_templates = TemplateFile.objects.filter(reusable=True)
    user_templates = TemplateFile.objects.filter(reusable=False).filter(added_by=request.user)
    templates = reusable_templates | user_templates
    template_sas_urls = {template.id: storage.generate_sas_url(template.thumbnail_path)
                         for template in templates}

    context = {"affinities": affinities, "stock_dict": stock_dict, "form": form_class,
               "footage_sas_urls": footage_sas_urls, "template_sas_urls": template_sas_urls,
               "templates": templates}
    return render(request, 'base/cart.html', context)


@method_decorator(login_required(login_url='login'), name='get')
class UserHistoryView(View):
    template_name = 'base/user_history.html'
    this_page = "history"

    def _handle_reassembly(self, user_request_id):
        user_request = UserRequest.objects.get(pk=user_request_id)
        videos = Video.objects.filter(user_request=user_request).filter(was_selected=True)
        for video in videos:
            recreate_ad(video, storage=storage)

    def _handle_report_generation(self, user_request_id):
        user_request = UserRequest.objects.get(pk=user_request_id)
        selected_videos = Video.objects.filter(user_request=user_request).filter(was_selected=True)
        report_filename = generate_excel_report(selected_videos)
        response = FileResponse(open(report_filename, 'rb'))
        os.remove(report_filename)
        return response

    def get(self, request, *args, **kwargs):
        user_requests = UserRequest.objects.filter(user=request.user.id).all()
        storage_files = storage.list_blobs(detailed=False, prefix='media/')

        video_sas_urls = {video.id: storage.generate_sas_url(video.path)
                          for video in Video.objects.filter(user_request__in=user_requests).filter(was_selected=True)
                          if video.path in storage_files}
        footage_sas_urls = {}
        thumbnail_sas_urls = {}
        for footage in ProcessedFootage.objects.filter(user_request__in=user_requests).filter(was_selected=True):
            if footage.footage.path in storage_files:
                footage_sas_urls[footage.footage.id] = storage.generate_sas_url(footage.footage.path)
            else:
                footage_sas_urls[footage.footage.id] = ""
            if footage.footage.thumbnail_path in storage_files:
                thumbnail_sas_urls[footage.footage.id] = storage.generate_sas_url(footage.footage.thumbnail_path)
            else:
                thumbnail_sas_urls[footage.footage.id] = ""
        context = {"user_requests": user_requests, "thumbnail_sas_urls": thumbnail_sas_urls,
                   "footage_sas_urls": footage_sas_urls, "video_sas_urls": video_sas_urls}
        return render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        for key in request.POST:
            if key.startswith("report-btn"):
                return self._handle_report_generation(user_request_id=key.split('_')[-1])
            elif key.startswith("render-vid-btn"):
                self._handle_reassembly(user_request_id=key.split('_')[-1])
        return redirect(self.this_page)


@login_required(login_url="login")
def user_content_view(request):
    footage_sas_urls = {footage.id: storage.generate_sas_url(footage.path)
                        for footage in Footage.objects.filter(added_by=request.user)}
    template_sas_urls = {template.id: storage.generate_sas_url(template.thumbnail_path)
                         for template in TemplateFile.objects.filter(added_by=request.user)}
    context = {"footage_sas_urls": footage_sas_urls, "template_sas_urls": template_sas_urls}
    return render(request, "base/user_content.html", context)

