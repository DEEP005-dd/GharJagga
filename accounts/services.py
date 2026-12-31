from django.apps import apps
from django.contrib.auth import get_user_model

from .models import SellerVerificationRequest, SellerVerificationStatus, UserRole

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


def _safe_unread_count(user, room_field):
    """Return unread messages for user excluding messages sent by the user themselves."""
    if not apps.is_installed("messaging"):
        return 0
    try:
        msg_model = apps.get_model("messaging", "Message")
    except LookupError:
        return 0
    return msg_model.objects.filter(**{room_field: user, "is_read": False}).exclude(sender=user).count()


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


def _get_user_submitted_reports(user):
    """Return property reports submitted by the given user, newest first."""
    if not apps.is_installed("properties"):
        return []
    try:
        report_model = apps.get_model("properties", "PropertyReport")
    except LookupError:
        return []
    return list(
        report_model.objects.filter(reporter=user)
        .select_related("property", "reviewed_by")
        .order_by("-created_at")
    )


def get_buyer_dashboard_context(user):
    saved_count = _safe_model_count("properties", "Favorite", user=user)
    inquiry_count = _safe_model_count("messaging", "ChatRoom", buyer=user)
    unread_count = _safe_unread_count(user, "room__buyer")

    available_properties = []
    favorite_properties = []
    if apps.is_installed("properties"):
        try:
            prop_model = apps.get_model("properties", "Property")
            fav_model = apps.get_model("properties", "Favorite")
            available_properties = list(
                prop_model.objects.filter(status="available", is_approved=True).prefetch_related("images")[:6]
            )
            favorite_properties = [
                fav.property
                for fav in fav_model.objects.filter(
                    user=user, property__status="available", property__is_approved=True
                )
                .select_related("property")
                .prefetch_related("property__images")[:6]
            ]
        except LookupError:
            available_properties = []
            favorite_properties = []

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
        "available_properties": available_properties,
        "favorite_properties": favorite_properties,
        "my_reports": _get_user_submitted_reports(user),
        "recent_activities": _build_user_account_activities(user),
    }


def get_seller_profile_stats(user):
    """Return real-time database counts of properties sold, rented, available, and total for a seller."""
    return {
        "sold_count": _safe_model_count(
            "properties", "Property", owner=user, listing_type="sale", status="sold"
        ),
        "rented_count": _safe_model_count(
            "properties", "Property", owner=user, listing_type="rent", status="sold"
        ),
        "available_count": _safe_model_count(
            "properties", "Property", owner=user, status="available"
        ),
        "total_count": _safe_model_count("properties", "Property", owner=user),
    }


def get_seller_dashboard_context(user):
    total_listings = _safe_model_count("properties", "Property", owner=user)
    available_properties = _safe_model_count("properties", "Property", owner=user, status="available")
    sold_properties = _safe_model_count("properties", "Property", owner=user, status="sold")
    pending_approval = _safe_model_count("properties", "Property", owner=user, status="pending")
    inquiries_received = _safe_model_count("messaging", "ChatRoom", seller_or_agent=user)
    unread_messages = _safe_unread_count(user, "room__seller_or_agent")

    seller_properties = []
    property_activities = []
    if apps.is_installed("properties"):
        try:
            prop_model = apps.get_model("properties", "Property")
            seller_properties = list(
                prop_model.objects.filter(owner=user).prefetch_related("images")[:6]
            )
            for p in seller_properties[:4]:
                property_activities.append(
                    {
                        "title": f"Submitted '{p.title}'",
                        "detail": f"{p.get_category_display()} • {p.city} • NPR {p.price_display}",
                        "timestamp": p.created_at,
                        "badge": p.get_status_display(),
                    }
                )
        except LookupError:
            seller_properties = []

    activities = list(_build_user_account_activities(user))
    verification_summary = user.get_seller_verification_summary()
    for vr in verification_summary["history"][:5]:
        activities.append(
            {
                "title": f"Profile verification request (#{vr.attempt_number})",
                "detail": f"Legal Name: {vr.full_legal_name} • Status: {vr.get_status_display()}",
                "timestamp": vr.reviewed_at or vr.created_at,
                "badge": vr.get_status_display(),
            }
        )

    activities = sorted(
        property_activities + activities,
        key=lambda item: item["timestamp"],
        reverse=True,
    )

    return {
        "summary_cards": [
            {
                "label": "Total Property Listings",
                "value": total_listings,
                "meta": "All listings owned by you",
                "tone": "primary",
            },
            {
                "label": "Available Properties",
                "value": available_properties,
                "meta": "Active on marketplace",
                "tone": "success",
            },
            {
                "label": "Sold Properties",
                "value": sold_properties,
                "meta": "Completed transactions",
                "tone": "neutral",
            },
            {
                "label": "Pending Approval Listings",
                "value": pending_approval,
                "meta": "Awaiting moderation",
                "tone": "accent",
            },
        ],
        "inquiries_received_count": inquiries_received,
        "messages_count": unread_messages,
        "seller_properties": seller_properties,
        "verification_summary": verification_summary,
        "my_reports": _get_user_submitted_reports(user),
        "recent_activities": activities,
    }


def get_agent_dashboard_context(user):
    # Agents only manage listings explicitly assigned/authorized to them
    authorized_listings = _safe_model_count("properties", "Property", agent=user)
    active_inquiries = _safe_model_count("messaging", "ChatRoom", seller_or_agent=user)
    verified_agents_total = User.objects.filter(role=UserRole.AGENT, is_verified=True).count()

    assigned_properties = []
    if apps.is_installed("properties"):
        try:
            prop_model = apps.get_model("properties", "Property")
            assigned_properties = list(
                prop_model.objects.filter(agent=user).prefetch_related("images")[:4]
            )
        except LookupError:
            assigned_properties = []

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
        "authorized_listings_count": authorized_listings,
        "client_inquiries_count": active_inquiries,
        "verified_agents_count": verified_agents_total,
        "assigned_properties": assigned_properties,
        "featured_agent_property": assigned_properties[0] if assigned_properties else None,
        "my_reports": _get_user_submitted_reports(user),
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
    pending_seller_verifications_count = SellerVerificationRequest.objects.filter(
        status=SellerVerificationStatus.PENDING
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

    open_reports_count = 0
    if apps.is_installed("properties"):
        try:
            report_model = apps.get_model("properties", "PropertyReport")
            open_reports_count = report_model.objects.filter(
                status__in=["pending", "under_review"]
            ).count()
            for r in report_model.objects.select_related("property", "reporter")[:5]:
                reporter_label = r.reporter.display_name if r.reporter else "User"
                recent_activities.append(
                    {
                        "title": f"Listing reported: '{r.property.title}'",
                        "detail": f"{r.get_reason_display()} • Reported by {reporter_label}",
                        "timestamp": r.created_at,
                        "badge": r.get_status_display(),
                    }
                )
        except LookupError:
            open_reports_count = 0

    recent_activities = sorted(
        recent_activities,
        key=lambda item: item["timestamp"],
        reverse=True,
    )[:10]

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
        "open_reports_count": open_reports_count,
        "pending_seller_verifications_count": pending_seller_verifications_count,
        "recent_users": recent_users,
        "role_breakdown": role_breakdown,
        "my_reports": _get_user_submitted_reports(user),
        "recent_activities": recent_activities,
        "is_admin_shell": True,
    }


def get_admin_user_detail_context(target_user):
    """Build full database-backed profile and activity summary for a specific user."""
    owned_properties = []
    owned_count = 0
    assigned_count = 0
    favorites_count = _safe_model_count("properties", "Favorite", user=target_user)
    inquiries_sent_count = _safe_model_count("properties", "PropertyInquiry", sender=target_user)
    reports_submitted_count = _safe_model_count("properties", "PropertyReport", reporter=target_user)
    chat_rooms_count = 0
    user_reports = []

    if apps.is_installed("properties"):
        try:
            prop_model = apps.get_model("properties", "Property")
            owned_qs = prop_model.objects.filter(owner=target_user).prefetch_related("images")
            owned_count = owned_qs.count()
            owned_properties = list(owned_qs[:6])
            assigned_count = prop_model.objects.filter(agent=target_user).count()

            report_model = apps.get_model("properties", "PropertyReport")
            user_reports = list(
                report_model.objects.filter(reporter=target_user)
                .select_related("property")
                .order_by("-created_at")[:6]
            )
        except LookupError:
            pass

    if apps.is_installed("messaging"):
        try:
            room_model = apps.get_model("messaging", "ChatRoom")
            chat_rooms_count = (
                room_model.objects.filter(buyer=target_user).count()
                + room_model.objects.filter(seller_or_agent=target_user).count()
            )
        except LookupError:
            chat_rooms_count = 0

    return {
        "target_user": target_user,
        "owned_properties": owned_properties,
        "owned_properties_count": owned_count,
        "assigned_properties_count": assigned_count,
        "favorites_count": favorites_count,
        "inquiries_sent_count": inquiries_sent_count,
        "reports_submitted_count": reports_submitted_count,
        "chat_rooms_count": chat_rooms_count,
        "user_reports": user_reports,
        "is_admin_shell": True,
    }
