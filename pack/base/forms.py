from django.forms import ModelForm
from django import forms
from .models import UserRequest, Query, Brand, TemplateFile, Footage
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError


def validate_email(value):
    if User.objects.filter(email=value).exists():
        raise ValidationError(f"Email {value} is taken.")


class SignupForm(UserCreationForm):
    email = forms.EmailField(validators=[validate_email])

    class Meta:
        model = User
        fields = ("username", "email",)


class ImagesModelChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj


class UserRequestForm(ModelForm):
    brand = ImagesModelChoiceField(queryset=Brand.objects.all(), widget=forms.RadioSelect())

    class Meta:
        model = UserRequest
        fields = ["description", "brand"]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 5, 'cols': 70}),
        }


class UpdateQueryForm(ModelForm):
    shutterstock_options = forms.CharField(
        label='Shutterstock options', required=False
    )
    class Meta:
        model = Query
        fields = ["use_adobe", "use_shutterstock", 'use_mediapool',
                  "content_type", "limit", "orientation",
                  "shutterstock_options",
                  "gender", "ethnicity", "age", "number"]
        widgets = {
            'limit': forms.NumberInput(attrs={
                'min': '1',
                'max': '200',
            }),
        }


calendar_widget = forms.DateInput(
    attrs={
        'class': 'form-control',
        'type': 'date',
        'style': 'background-color: #444; color: white; border: 1px solid black;',
    }
)


class UploadFileForm(ModelForm):
    video_template = forms.FileField(required=False)

    class Meta:
        model = TemplateFile
        fields = ["video_template", "reusable", "license_end"]
        widgets = {
            'license_end': calendar_widget
        }


class UploadFootageForm(ModelForm):

    class Meta:
        model = Footage
        fields = ["title", "source", "reusable", "license_end"]
        widgets = {
            'title': forms.Textarea(attrs={'rows': 3, 'cols': 50}),
            'license_end': calendar_widget
        }

    def __init__(self, *args, **kwargs):
        super(UploadFootageForm, self).__init__(*args, **kwargs)
        self.fields['title'].required = False
