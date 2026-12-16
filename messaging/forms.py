from django import forms


class ChatMessageForm(forms.Form):
    message = forms.CharField(
        max_length=2000,
        strip=True,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "maxlength": "2000",
                "placeholder": "Write a private message...",
            }
        ),
    )

    def clean_message(self):
        value = (self.cleaned_data.get("message") or "").strip()
        if not value:
            raise forms.ValidationError("Message cannot be blank.")
        return value
