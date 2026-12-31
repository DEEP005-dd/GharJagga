import os
import re
from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import PasswordChangeForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from .models import SellerVerificationRequest, UserRole

User = get_user_model()

PUBLIC_ROLE_CHOICES = [
    (UserRole.BUYER, "Buyer — Browse & inquire about properties"),
    (UserRole.SELLER, "Seller — List & manage my own properties"),
    (UserRole.AGENT, "Agent — Represent clients & listings"),
]
ALLOWED_PUBLIC_ROLES = {UserRole.BUYER, UserRole.SELLER, UserRole.AGENT}


def _validate_phone(phone):
    cleaned = re.sub(r"[\s\-()]", "", phone or "")
    if not re.match(r"^\+?\d{7,15}$", cleaned):
        raise ValidationError("Enter a valid phone number (7 to 15 digits).")
    return phone.strip()


class RegistrationForm(UserCreationForm):
    full_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Aarav Shrestha"}),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={"placeholder": "you@example.com"}),
    )
    phone_number = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={"placeholder": "+977 98XXXXXXXX"}),
    )
    role = forms.ChoiceField(
        choices=PUBLIC_ROLE_CHOICES,
        initial=UserRole.BUYER,
        required=True,
        label="Account Role",
    )
    terms_accepted = forms.BooleanField(
        required=True,
        label="I agree to the Gharjagga Terms & Conditions",
        error_messages={"required": "You must accept the Terms & Conditions to register."},
    )

    class Meta:
        model = User
        fields = ("full_name", "email", "phone_number", "role", "password1", "password2", "terms_accepted")

    def clean_full_name(self):
        name = self.cleaned_data.get("full_name", "").strip()
        if len(name) < 2:
            raise ValidationError("Full name must be at least 2 characters.")
        return name

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

    def clean_phone_number(self):
        return _validate_phone(self.cleaned_data.get("phone_number"))

    def clean_role(self):
        role = self.cleaned_data.get("role")
        if role not in ALLOWED_PUBLIC_ROLES:
            raise ValidationError("Invalid account role selection.")
        return role

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.full_name = self.cleaned_data["full_name"]
        user.phone_number = self.cleaned_data["phone_number"]
        user.role = self.cleaned_data["role"]
        user.terms_accepted = True
        user.terms_accepted_at = timezone.now()
        if not user.username:
            user.username = User.objects._generate_username(user.email)
        if commit:
            user.save()
        return user


class LoginForm(forms.Form):
    identifier = forms.CharField(
        label="Email or Username",
        max_length=150,
        widget=forms.TextInput(attrs={"placeholder": "Enter your email or username", "autocomplete": "username"}),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(attrs={"placeholder": "Enter your password", "autocomplete": "current-password"}),
    )
    remember_me = forms.BooleanField(
        required=False,
        label="Keep me signed in for 14 days",
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        self.suspension_info = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        identifier = cleaned_data.get("identifier", "").strip()
        password = cleaned_data.get("password")

        if identifier and password:
            candidate = (
                User.objects.filter(
                    Q(email__iexact=identifier) | Q(username__iexact=identifier)
                )
                .order_by("id")
                .first()
            )
            if candidate and candidate.check_password(password):
                candidate.check_and_lift_expired_suspension()
                if candidate.is_currently_suspended:
                    info = candidate.get_suspension_context()
                    self.suspension_info = info
                    self.user_cache = None
                    raise ValidationError(
                        f"Your account is suspended until {info['until_display']}. "
                        f"Reason: {info['reason']} "
                        f"Future improvements required: {info['improvements']}"
                    )

            self.user_cache = authenticate(
                self.request,
                username=identifier,
                password=password,
            )
            if self.user_cache is None:
                raise ValidationError("Invalid email/username or password. Please try again.")
            if not self.user_cache.is_active:
                raise ValidationError("This account is inactive. Please contact support.")
        return cleaned_data

    def get_user(self):
        return self.user_cache


class ProfileUpdateForm(forms.ModelForm):
    """Allows editing safe profile fields only; role and privilege fields are excluded."""

    class Meta:
        model = User
        fields = ("full_name", "email", "phone_number", "profile_picture")
        widgets = {
            "full_name": forms.TextInput(attrs={"placeholder": "Full name"}),
            "email": forms.EmailInput(attrs={"placeholder": "Email address"}),
            "phone_number": forms.TextInput(attrs={"placeholder": "+977 98XXXXXXXX"}),
        }

    def clean_full_name(self):
        name = self.cleaned_data.get("full_name", "").strip()
        if len(name) < 2:
            raise ValidationError("Full name must be at least 2 characters.")
        return name

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("Another account is already using this email address.")
        return email

    def clean_phone_number(self):
        return _validate_phone(self.cleaned_data.get("phone_number"))

    def clean_profile_picture(self):
        picture = self.cleaned_data.get("profile_picture")
        if picture and hasattr(picture, "size") and picture.size > 2 * 1024 * 1024:
            raise ValidationError("Profile picture must be smaller than 2 MB.")
        return picture


class CustomPasswordChangeForm(PasswordChangeForm):
    """Styled wrapper around Django's PasswordChangeForm."""
    pass


class UserSuspensionForm(forms.Form):
    """Form allowing administrators to soft-ban (suspend) a user with till date, reason, and future improvements."""

    suspended_until = forms.DateTimeField(
        label="Suspend Till Date & Time",
        input_formats=[
            "%Y-%m-%dT%H:%M",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
        ],
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )
    suspension_reason = forms.CharField(
        label="Reason for Suspension",
        min_length=5,
        max_length=1000,
        strip=True,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Explain the policy breach or issue that led to this temporary suspension...",
            }
        ),
    )
    suspension_improvements = forms.CharField(
        label="Future Improvements Required",
        min_length=5,
        max_length=1000,
        strip=True,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Specify the corrective steps or future improvements expected from this user...",
            }
        ),
    )

    def clean_suspended_until(self):
        until_dt = self.cleaned_data.get("suspended_until")
        if until_dt and timezone.is_naive(until_dt):
            until_dt = timezone.make_aware(until_dt, timezone.get_current_timezone())
        if until_dt and until_dt <= timezone.now():
            raise ValidationError("Suspension till date must be in the future.")
        return until_dt


ALLOWED_VERIFICATION_DOC_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
MAX_VERIFICATION_DOC_SIZE = 10 * 1024 * 1024  # 10 MB


def _validate_verification_document(uploaded_file, label="Document"):
    if not uploaded_file:
        return uploaded_file
    _, ext = os.path.splitext(uploaded_file.name or "")
    if ext.lower() not in ALLOWED_VERIFICATION_DOC_EXTENSIONS:
        raise ValidationError(
            f"{label} must be a PDF, JPG, JPEG, PNG, or WebP file."
        )
    if hasattr(uploaded_file, "size") and uploaded_file.size > MAX_VERIFICATION_DOC_SIZE:
        raise ValidationError(f"{label} must be 10 MB or smaller.")
    return uploaded_file


class SellerVerificationRequestForm(forms.ModelForm):
    """Seller profile verification form with strict legal name and document validation."""

    class Meta:
        model = SellerVerificationRequest
        fields = [
            "full_legal_name",
            "date_of_birth",
            "id_document",
            "professional_certifications",
            "experience_certificates",
            "verification_notes",
        ]
        widgets = {
            "full_legal_name": forms.TextInput(
                attrs={"placeholder": "Enter exact full legal name as on ID & profile"}
            ),
            "date_of_birth": forms.DateInput(
                attrs={"type": "date"},
            ),
            "id_document": forms.ClearableFileInput(
                attrs={"accept": ".pdf,.jpg,.jpeg,.png,.webp"}
            ),
            "professional_certifications": forms.ClearableFileInput(
                attrs={"accept": ".pdf,.jpg,.jpeg,.png,.webp"}
            ),
            "experience_certificates": forms.ClearableFileInput(
                attrs={"accept": ".pdf,.jpg,.jpeg,.png,.webp"}
            ),
            "verification_notes": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Describe your National ID/Citizenship details, property ownership or selling background, and any notes for our verification team...",
                }
            ),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["full_legal_name"].required = True
        self.fields["date_of_birth"].required = True
        self.fields["id_document"].required = True
        self.fields["verification_notes"].required = True
        self.fields["professional_certifications"].required = False
        self.fields["experience_certificates"].required = False
        if user and not self.is_bound and user.full_name:
            self.fields["full_legal_name"].initial = user.full_name

    def clean_full_legal_name(self):
        legal_name = " ".join((self.cleaned_data.get("full_legal_name") or "").split())
        if len(legal_name) < 2:
            raise ValidationError("Enter your full legal name.")
        if self.user:
            profile_name = " ".join((self.user.full_name or "").split())
            if not profile_name:
                raise ValidationError(
                    "Please set your Full Name in Profile Settings before submitting verification."
                )
            if legal_name.lower() != profile_name.lower():
                raise ValidationError(
                    f"Full legal name must match your Gharjagga profile name ({profile_name}) and your ID document."
                )
        return legal_name

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get("date_of_birth")
        if dob:
            today = timezone.localdate()
            if dob >= today:
                raise ValidationError("Date of birth must be in the past.")
            age_years = (today - dob).days / 365.2425
            if age_years < 18:
                raise ValidationError("Sellers must be at least 18 years old to verify their profile.")
            if dob.year < 1900:
                raise ValidationError("Enter a valid date of birth.")
        return dob

    def clean_verification_notes(self):
        notes = (self.cleaned_data.get("verification_notes") or "").strip()
        if len(notes) < 10:
            raise ValidationError(
                "Please provide meaningful verification notes (at least 10 characters)."
            )
        return notes

    def clean_id_document(self):
        doc = self.cleaned_data.get("id_document")
        if not doc:
            raise ValidationError("National ID or Citizenship document is required.")
        return _validate_verification_document(doc, "National ID / Citizenship document")

    def clean_professional_certifications(self):
        return _validate_verification_document(
            self.cleaned_data.get("professional_certifications"),
            "Professional certification",
        )

    def clean_experience_certificates(self):
        return _validate_verification_document(
            self.cleaned_data.get("experience_certificates"),
            "Experience certificate",
        )


class AdminVerificationDecisionForm(forms.Form):
    """Admin form to approve or reject a seller verification request."""

    DECISION_APPROVE = "approve"
    DECISION_REJECT = "reject"

    decision = forms.ChoiceField(
        choices=[
            (DECISION_APPROVE, "Approve"),
            (DECISION_REJECT, "Reject"),
        ]
    )
    rejection_reason = forms.CharField(
        required=False,
        max_length=1500,
        strip=True,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Enter the compulsory reason for rejecting this verification request...",
            }
        ),
    )

    def clean(self):
        cleaned = super().clean()
        decision = cleaned.get("decision")
        reason = (cleaned.get("rejection_reason") or "").strip()
        if decision == self.DECISION_REJECT:
            if not reason:
                self.add_error(
                    "rejection_reason",
                    "A rejection reason is compulsory when rejecting a verification request.",
                )
            elif len(reason) < 5:
                self.add_error(
                    "rejection_reason",
                    "Rejection reason must be at least 5 characters.",
                )
        return cleaned
