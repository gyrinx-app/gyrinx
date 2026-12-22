import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.functional import cached_property
from simple_history.models import HistoricalRecords

from gyrinx.accounts.validators import (
    validate_profile_colour,
    validate_profile_location,
    validate_social_links,
)
from gyrinx.badges import (
    HIDE_BADGE,
    PATREON_BADGES,
    STAFF_BADGE,
    BadgeDef,
    badge_by_slug,
    code_badge_slugs,
    everyone_badge_ids,
    granted_badges_by_id,
    invalidate_granted_badges,
    rank_for_tier_title,
)
from gyrinx.models import Archived, Base


class PatreonStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    FORMER = "former", "Former"
    DECLINED = "declined", "Declined"


class Badge(Base, Archived):
    slug = models.SlugField(
        max_length=50,
        unique=True,
        help_text=(
            "Short name used internally and stored against anyone who picks "
            "this badge. Changing it later un-picks the badge for everybody "
            "displaying it, so choose it once."
        ),
    )
    title = models.CharField(
        max_length=100,
        help_text="What this badge is called, shown in the badge picker.",
    )
    description = models.CharField(
        max_length=200,
        help_text=(
            "The one-line explanation shown when somebody hovers the badge. "
            "Write it for a reader who has never seen it before."
        ),
    )
    artwork_url = models.CharField(
        max_length=500,
        blank=True,
        default="",
        help_text=(
            "Address of the SVG drawn beside the username. Upload a drawing to "
            "fill this in, or paste the address of one already uploaded. "
            "Colours are kept as drawn. Leave blank and nothing is drawn."
        ),
    )
    rank = models.IntegerField(
        default=0,
        help_text=(
            "Breaks the tie when somebody holds several badges and has not "
            "picked one. The supporter tiers rank 1 to 3 and staff ranks 100, "
            "so the default of 0 means a supporter keeps showing their "
            "supporter badge."
        ),
    )
    auto_display = models.BooleanField(
        default=False,
        help_text=(
            "Show this badge to people who hold it without them choosing it. "
            "Leave off for anything granted widely — on, it would appear "
            "beside every holder's name the moment it is granted."
        ),
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "badge"
        verbose_name_plural = "badges"
        ordering = ["title"]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.slug in code_badge_slugs():
            raise ValidationError(
                {"slug": f'"{self.slug}" is the name of a built-in badge.'}
            )

    def as_def(self) -> BadgeDef:
        return BadgeDef(
            slug=self.slug,
            title=self.title,
            rank=self.rank,
            description=self.description,
            artwork_url=self.artwork_url,
            auto_display=self.auto_display,
            id=self.id,
        )


class BadgeGrant(Base):
    class Audience(models.TextChoices):
        USER = "user", "A single person"
        EVERYONE = "everyone", "Everyone"

    badge = models.ForeignKey(
        Badge,
        on_delete=models.CASCADE,
        related_name="grants",
    )
    audience = models.CharField(
        max_length=20,
        choices=Audience.choices,
        default=Audience.USER,
        help_text=(
            "Who this grant covers. Granting to everyone adds the badge to "
            "every account's picker; it changes nobody's displayed badge "
            "unless the badge is set to show automatically."
        ),
    )
    # settings.AUTH_USER_MODEL is not a str in the stubs, so the deprecated
    # ``null: bool`` overload is the one that matches.
    user = models.ForeignKey(  # ty: ignore[deprecated]
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="badge_grants",
        help_text="The person granted the badge. Leave blank when granting to everyone.",
    )
    granted_by = models.ForeignKey(  # ty: ignore[deprecated]
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="badges_granted",
    )
    reason = models.TextField(
        blank=True,
        default="",
        help_text="Why this was granted. Internal note — never shown to anyone.",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "badge grant"
        verbose_name_plural = "badge grants"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(audience="user", user__isnull=False)
                    | models.Q(audience="everyone", user__isnull=True)
                ),
                name="badgegrant_user_matches_audience",
            ),
            models.UniqueConstraint(
                fields=["badge", "user"],
                condition=models.Q(audience="user"),
                name="badgegrant_one_per_person",
            ),
            models.UniqueConstraint(
                fields=["badge"],
                condition=models.Q(audience="everyone"),
                name="badgegrant_one_everyone",
            ),
        ]

    def __str__(self):
        if self.audience == self.Audience.EVERYONE:
            return f"{self.badge} — everyone"
        return f"{self.badge} — {self.user}"

    def clean(self):
        super().clean()
        if self.audience == self.Audience.USER and self.user_id is None:
            raise ValidationError({"user": "Say who is being granted this badge."})
        if self.audience == self.Audience.EVERYONE and self.user_id is not None:
            raise ValidationError(
                {"user": "A grant to everyone names nobody in particular."}
            )


@receiver(post_save, sender=Badge)
@receiver(post_delete, sender=Badge)
@receiver(post_save, sender=BadgeGrant)
@receiver(post_delete, sender=BadgeGrant)
def _clear_badge_cache(sender, **kwargs):
    invalidate_granted_badges()


class UserProfile(Base):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    tos_agreed_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the user agreed to the Terms of Service",
    )
    patreon_status = models.CharField(
        max_length=20,
        choices=PatreonStatus.choices,
        blank=True,
        default="",
        help_text="Current Patreon membership status",
    )
    patreon_tier = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Patreon tier title (e.g. Scummer)",
    )
    patreon_member_id = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Patreon member UUID for deduplication",
    )
    patreon_email = models.EmailField(
        blank=True,
        default="",
        help_text="Email address from Patreon webhook",
    )
    selected_badge = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Slug of the supporter badge the user has chosen to display "
        "(blank = no badge).",
    )
    timezone = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text="IANA timezone used when showing timestamps. Blank until "
        "detected from the browser or IP country, or chosen on the "
        "account page.",
    )

    bio = models.CharField(max_length=150, blank=True, default="", db_default="")
    location = models.CharField(
        max_length=20,
        blank=True,
        default="",
        db_default="",
        validators=[validate_profile_location],
    )
    instagram_handle = models.CharField(
        max_length=30, blank=True, default="", db_default=""
    )
    discord_handle = models.CharField(
        max_length=32, blank=True, default="", db_default=""
    )
    discord_user_id = models.CharField(
        max_length=20, blank=True, default="", db_default=""
    )
    picture = models.ImageField(
        upload_to="profile-pictures/", blank=True, default="", db_default=""
    )
    social_links = models.JSONField(
        default=list, db_default=[], blank=True, validators=[validate_social_links]
    )
    colour = models.CharField(
        max_length=20,
        blank=True,
        default="",
        db_default="",
        validators=[validate_profile_colour],
    )

    history = HistoricalRecords(table_name="core_historicaluserprofile")

    class Meta:
        db_table = "core_userprofile"
        verbose_name = "user profile"
        verbose_name_plural = "user profiles"

    def __str__(self):
        return f"{self.user.username} profile"

    def record_tos_agreement(self):
        self.tos_agreed_at = timezone.now()
        self.save()

    @property
    def current_tier_rank(self) -> int:
        if self.patreon_status != PatreonStatus.ACTIVE:
            return 0
        return rank_for_tier_title(self.patreon_tier)

    @property
    def unlocked_badges(self) -> list[BadgeDef]:
        rank = self.current_tier_rank
        if rank <= 0:
            return []
        return [b for b in PATREON_BADGES if b.rank <= rank]

    @cached_property
    def _own_badge_grant_ids(self) -> set[uuid.UUID]:
        return {grant.badge_id for grant in self.user.badge_grants.all()}

    @property
    def granted_badges(self) -> list[BadgeDef]:
        badges = granted_badges_by_id()
        held = self._own_badge_grant_ids | set(everyone_badge_ids())
        return [badges[badge_id] for badge_id in held if badge_id in badges]

    @property
    def available_badges(self) -> list[BadgeDef]:
        badges = list(self.unlocked_badges)
        if self.user.is_staff:
            badges.append(STAFF_BADGE)
        badges.extend(self.granted_badges)
        return badges

    @property
    def eligible_badge_slugs(self) -> set[str]:
        return {b.slug for b in self.available_badges}

    @cached_property
    def display_badge(self) -> BadgeDef | None:
        available = self.available_badges
        if not available:
            return None
        if self.selected_badge == HIDE_BADGE:
            return None
        if self.selected_badge in self.eligible_badge_slugs:
            return badge_by_slug(self.selected_badge)
        automatic = [badge for badge in available if badge.auto_display]
        if not automatic:
            return None
        return max(automatic, key=lambda b: b.rank)


class ProfilePin(models.Model):
    """An account's chosen gang or campaign, identified by its edition reader."""

    profile = models.ForeignKey(
        UserProfile, on_delete=models.CASCADE, related_name="pins"
    )
    edition = models.CharField(max_length=3, choices=[("n23", "N23"), ("n26", "N26")])
    record_key = models.CharField(max_length=64)

    def __str__(self):
        return f"{self.edition}:{self.record_key} on profile {self.profile_id}"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "edition", "record_key"], name="unique_profile_pin"
            ),
        ]
