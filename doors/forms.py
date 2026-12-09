from django import forms
from .models import Inquiry, Door
from .validators import normalize_phone


def honeypot_field():
    """Hidden trap field. Humans never see it; naive bots fill every input."""
    return forms.CharField(
        required=False,
        label='Leave this field empty',
        widget=forms.TextInput(attrs={'tabindex': '-1', 'autocomplete': 'off'}),
    )


class InquiryForm(forms.ModelForm):
    # Filled in by the price estimator on the door page. Not stored as columns:
    # the view re-prices the size on the server and appends a summary line to
    # the message, so a browser can never dictate the price.
    size_height = forms.DecimalField(
        required=False, min_value=12, max_value=120, max_digits=6, decimal_places=2,
        widget=forms.HiddenInput,
    )
    size_width = forms.DecimalField(
        required=False, min_value=12, max_value=120, max_digits=6, decimal_places=2,
        widget=forms.HiddenInput,
    )

    website = honeypot_field()

    def clean_phone(self):
        return normalize_phone(self.cleaned_data['phone'])

    def clean_message(self):
        message = self.cleaned_data['message'].strip()
        if len(message) > 3000:
            raise forms.ValidationError('Please keep your message under 3000 characters.')
        return message

    class Meta:
        model = Inquiry
        fields = ['name', 'phone', 'email', 'location', 'message']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Your Full Name'
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '+91 98765 43210'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'your@email.com'
            }),
            'location': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'City, State'
            }),
            'message': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Tell us about your requirements — dimensions, quantity, finish preference...',
                'rows': 5
            }),
        }


class ContactForm(forms.Form):
    name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={
        'class': 'form-control', 'placeholder': 'Your Full Name'
    }))
    phone = forms.CharField(max_length=15, widget=forms.TextInput(attrs={
        'class': 'form-control', 'placeholder': '+91 98765 43210'
    }))
    email = forms.EmailField(required=False, widget=forms.EmailInput(attrs={
        'class': 'form-control', 'placeholder': 'your@email.com'
    }))
    message = forms.CharField(max_length=3000, widget=forms.Textarea(attrs={
        'class': 'form-control', 'placeholder': 'How can we help you?', 'rows': 5
    }))
    website = honeypot_field()

    def clean_phone(self):
        return normalize_phone(self.cleaned_data['phone'])

class PreviewRequestForm(forms.Form):
    """Validates everything the AI-preview endpoint receives from the browser."""

    MAX_UPLOAD_BYTES = 10 * 1024 * 1024
    MAX_PIXELS = 24_000_000   # ~24 MP: covers 12-24 MP phone photos; keeps decode memory bounded
    ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP'}

    door_id = forms.ModelChoiceField(
        queryset=Door.objects.all(),
        error_messages={
            'required': 'Please select a door.',
            'invalid_choice': 'That door does not exist.',
        },
    )

    house_image = forms.ImageField(
        error_messages={
            'required': 'Please upload a photo of your entrance.',
            'invalid_image': 'Please upload a valid JPG, PNG or WebP photo.',
        },
    )

    rect_x = forms.FloatField(min_value=0, max_value=100)
    rect_y = forms.FloatField(min_value=0, max_value=100)
    rect_w = forms.FloatField(min_value=1, max_value=100)
    rect_h = forms.FloatField(min_value=1, max_value=100)

    def clean_house_image(self):
        f = self.cleaned_data['house_image']

        if f.size > self.MAX_UPLOAD_BYTES:
            raise forms.ValidationError(
                'Photo is too large. Maximum size is 10 MB.'
            )

        img = f.image

        if img.format not in self.ALLOWED_FORMATS:
            raise forms.ValidationError(
                'Only JPG, PNG or WebP photos are supported.'
            )

        if img.width * img.height > self.MAX_PIXELS:
            raise forms.ValidationError(
                'Photo resolution is too high (max about 24 megapixels). Please use a smaller photo.'
            )

        f.seek(0)
        return f

    def clean(self):
        data = super().clean()

        try:
            if (
                data['rect_x'] + data['rect_w'] > 100
                or data['rect_y'] + data['rect_h'] > 100
            ):
                raise forms.ValidationError(
                    'The marked area must stay inside the photo.'
                )
        except KeyError:
            pass

        return data
