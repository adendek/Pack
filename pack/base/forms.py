from django.forms import ModelForm
from django import forms
from .models import UserRequest, Query, Brand, TemplateFile, Footage, Dog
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


class DogForm(forms.ModelForm):
    """Form to register a new dog profile on the platform."""
    class Meta:
        model = Dog
        fields = ['name', 'age', 'breed']
        labels = {
            'name': 'Imię psa',
            'age': 'Wiek (w latach)',
            'breed': 'Rasa psa',
        }
        # Adding CSS styling hooks to match our modern layout
        widgets = {
            'name': forms.TextInput(attrs={
                'style': 'width: 100%; padding: 10px; background: rgba(255,255,255,0.05); border: 1px solid #444; border-radius: 6px; color: #fff; margin-bottom: 15px;'
            }),
            'age': forms.NumberInput(attrs={
                'style': 'width: 100%; padding: 10px; background: rgba(255,255,255,0.05); border: 1px solid #444; border-radius: 6px; color: #fff; margin-bottom: 15px;',
                'min': '0'
            }),
            'breed': forms.Select(attrs={
                'style': 'width: 100%; padding: 10px; background: #222; border: 1px solid #444; border-radius: 6px; color: #fff; margin-bottom: 15px;'
            }),
        }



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
