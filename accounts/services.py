from django.apps import apps
from django.contrib.auth import get_user_model

from .models import UserRole

User = get_user_model()


def _safe_model_count(app_label, model_name, **filters):
    """Return an actual database count if the app/model exists, otherwise 0."""
    if not apps.is_installed(app_label):
        return 0
    try:
        model = apps.get_model(app_label, model_name)
    except LookupError:
        return 0
    return model.objects.filter(**filters).count()


def _build_user_account_activities(user):
    """Build real timestamped activity items from the user's database record."""
    activities = []
    if user.last_login:
        activities.append(
            {
                "title": "Signed in to Gharjagga",
                "detail": f"Authenticated as {user.get_role_display()}",
                "timestamp": user.last_login,
                "badge": "Session",
            }
        )
    if user.terms_accepted_at:
        activities.append(
            {
                "title": "Accepted Marketplace Terms",
                "detail": "Account compliance recorded",
                "timestamp": user.terms_accepted_at,
                "badge": "Security",
            }
        )
    activities.append(
        {
            "title": "Account Created",
            "detail": f"Registered with {user.email}",
            "timestamp": user.date_joined,
            "badge": "Account",
        }
    )
    return activities


def get_buyer_dashboard_context(user):
    saved_count = _safe_model_count("properties", "Favorite", user=user)
    inquiry_count = _safe_model_count("messaging", "ChatRoom", buyer=user)
    unread_count = _safe_model_count("messaging", "Message", room__buyer=user, is_read=False)

    return {
        "summary_cards": [
            {
                "label": "Saved Properties",
                "value": saved_count,
                "meta": "From favorites in database",
                "tone": "primary",
            },
            {
                "label": "Active Inquiries",
                "value": inquiry_count,
                "meta": "Conversations with owners/agents",
                "tone": "accent",
            },
            {
                "label": "Unread Messages",
                "value": unread_count,
                "meta": "Pending replies",
                "tone": "neutral",
            },
            {
                "label": "Account Status",
                "value": "Verified" if user.is_verified else "Active",
                "meta": f"Role: {user.get_role_display()}",
                "tone": "success",
            },
        ],
        "recent_activities": _build_user_account_activities(user),
    }


def get_seller_dashboard_context(user):
    total_listings = _safe_model_count("properties", "Property", owner=user)
    pending_moderation = _safe_model_count("properties", "Property", owner=user, status="pending")
    inquiry_count = _safe_model_count("messaging", "ChatRoom", seller_or_agent=user)

    return {
        "summary_cards": [
            {
                "label": "My Listings",
                "value": total_listings,
                "meta": "Owned properties in database",
                "tone": "primary",
            },
            {
                "label": "Pending Moderation",
                "value": pending_moderation,
                "meta": "Awaiting review",
                "tone": "accent",
            },
            {
                "label": "Buyer Inquiries",
                "value": inquiry_count,
                "meta": "Active buyer threads",
                "tone": "neutral",
            },
            {
                "label": "Seller Status",
                "value": "Verified" if user.is_verified else "Standard",
                "meta": f"Role: {user.get_role_display()}",
                "tone": "success",
            },
        ],
        "recent_activities": _build_user_account_activities(user),
    }


def get_agent_dashboard_context(user):
    # Agents only manage listings explicitly assigned/authorized to them
    authorized_listings = _safe_model_count("properties", "Property", agent=user)
    active_inquiries = _safe_model_count("messaging", "ChatRoom", seller_or_agent=user)
    verified_agents_total = User.objects.filter(role=UserRole.AGENT, is_verified=True).count()

    return {
        "summary_cards": [
            {
                "label": "Authorized Listings",
                "value": authorized_listings,
                "meta": "Scoped strictly to your agent ID",
                "tone": "primary",
            },
            {
                "label": "Client Inquiries",
                "value": active_inquiries,
                "meta": "Assigned prospect chats",
                "tone": "accent",
            },
            {
                "label": "Verified Agents",
                "value": verified_agents_total,
                "meta": "Active on Gharjagga",
                "tone": "neutral",
            },
            {
                "label": "Agent Verification",
                "value": "Verified" if user.is_verified else "Pending",
                "meta": "License & ID review status",
                "tone": "success" if user.is_verified else "accent",
            },
        ],
        "recent_activities": _build_user_account_activities(user),
    }


def get_admin_dashboard_context(user):
    total_users = User.objects.count()
    buyers_count = User.objects.filter(role=UserRole.BUYER).count()
    sellers_count = User.objects.filter(role=UserRole.SELLER).count()
    buyers_and_sellers = buyers_count + sellers_count
    total_agents = User.objects.filter(role=UserRole.AGENT).count()
    admins_count = User.objects.filter(role=UserRole.ADMIN).count()
    pending_verifications = User.objects.filter(
        role=UserRole.AGENT, is_verified=False
    ).count()

    role_breakdown = [
        {"label": "Buyers", "count": buyers_count, "pct": round((buyers_count / total_users) * 100) if total_users else 0},
        {"label": "Sellers", "count": sellers_count, "pct": round((sellers_count / total_users) * 100) if total_users else 0},
        {"label": "Agents", "count": total_agents, "pct": round((total_agents / total_users) * 100) if total_users else 0},
        {"label": "Admins", "count": admins_count, "pct": round((admins_count / total_users) * 100) if total_users else 0},
    ]

    recent_users = User.objects.order_by("-date_joined")[:6]
    recent_activities = [
        {
            "title": f"{u.display_name} registered",
            "detail": f"Role: {u.get_role_display()} • {u.email}",
            "timestamp": u.date_joined,
            "badge": u.get_role_display(),
        }
        for u in recent_users
    ]

    return {
        "summary_cards": [
            {
                "label": "Total Users",
                "value": total_users,
                "meta": "Registered accounts in DB",
                "tone": "primary",
            },
            {
                "label": "Buyers & Sellers",
                "value": buyers_and_sellers,
                "meta": "Marketplace participants",
                "tone": "neutral",
            },
            {
                "label": "Registered Agents",
                "value": total_agents,
                "meta": "Consultant accounts",
                "tone": "accent",
            },
            {
                "label": "Pending Agent Verifications",
                "value": pending_verifications,
                "meta": "Unverified agent accounts",
                "tone": "accent",
            },
        ],
        "recent_users": recent_users,
        "role_breakdown": role_breakdown,
        "recent_activities": recent_activities,
        "is_admin_shell": True,
    }
