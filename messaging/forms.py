from django import forms

from .services import MAX_MESSAGE_LENGTH


class ChatMessageForm(forms.Form):
    message = forms.CharField(
        required=False,
        max_length=MAX_MESSAGE_LENGTH,
        strip=True,
        widget=forms.Textarea(
            attrs={
                "rows": 1,
                "maxlength": str(MAX_MESSAGE_LENGTH),
                "placeholder": "Type your message...",
            }
        ),
    )
    attachment = forms.FileField(required=False)
