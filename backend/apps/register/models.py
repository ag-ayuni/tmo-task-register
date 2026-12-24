"""The task register: tasks and everything that hangs off a task."""

from decimal import Decimal as Dec

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.masterdata.models import Direction, GroupMember, LookupValue, WorkGroup

LK = LookupValue.ListKey


def lookup(list_key: str, related_name: str = "+", **kwargs) -> models.ForeignKey:
    """A nullable link to a value of one dropdown list. PROTECT stops deleting a value in use."""
    return models.ForeignKey(
        LookupValue,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name=related_name,
        limit_choices_to={"list_key": list_key},
        **kwargs,
    )


def people_estimate() -> models.DecimalField:
    """1.55 only (see people_needed)."""
    return models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(Dec("0.1")), MaxValueValidator(200)],
    )


class Decision(models.TextChoices):
    """A work group leader's decision on a Direct task or on a link with another group."""

    PENDING = "pending", "Waiting for review"
    APPROVED = "approved", "Approved"
    CLARIFICATION = "clarification", "Needs clarification"
    TIMELINE = "timeline", "Change timeline"
    REJECTED = "rejected", "Rejected"


class Reviewed(models.Model):
    """
    The review of a partner row by the leader of the partner group: the group asked to deliver, as an
    Enable or Support partner of the task.
    """

    review = models.CharField(max_length=16, choices=Decision.choices, default=Decision.PENDING, db_index=True)
    review_note = models.CharField(max_length=500, blank=True)
    # From when the reviewing group can do it: given with a rejection (1.55), or with the earlier "Change timeline".
    review_date = models.DateField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    # When the row was added or last changed, so went (back) to the other group's leader (1.40): with the
    # task's submission, the start of the waiting time on the pending approvals page.
    review_requested_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True


def default_status(obj) -> None:
    """A task or activity without a status gets the standard one of its phase (1.44)."""
    if obj.progress_status_id is None:
        obj.progress_status_id = (
            LookupValue.objects.filter(list_key="progress_status", semantic=f"status_{obj.progress}")
            .values_list("id", flat=True)
            .first()
        )


class Task(models.Model):
    """One row of the Task Register (Simplified Task Register, sheet 2)."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        NEEDS_COMPLETION = "needs_completion", "Needs completion"
        READY = "ready", "Ready to include"
        LEADER_APPROVED = "leader_approved", "Leader Approved"
        IN_MASTER_PLAN = "in_master_plan", "In Master Plan"

    code = models.CharField(max_length=16, unique=True, editable=False)
    # Part of the sample register (System settings › Sample data, 1.35): removed by "Remove sample data".
    is_sample = models.BooleanField(default=False, db_index=True, editable=False)
    work_group = models.ForeignKey(WorkGroup, on_delete=models.PROTECT, related_name="tasks")

    # 1. Describe the task
    title = models.CharField(max_length=300)
    # Optional: what the task covers, its scope and expected result, in a few sentences.
    description = models.TextField(max_length=3000, blank=True)

    class Priority(models.TextChoices):
        CRITICAL = "critical", "Critical"
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    # How much the task matters to the programme (1.38); Medium until the group chooses.
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.MEDIUM, db_index=True)
    direction = models.ForeignKey(Direction, null=True, blank=True, on_delete=models.PROTECT, related_name="tasks")
    workstream = lookup(LK.WORKSTREAM)
    sub_objective = lookup(LK.SUB_OBJECTIVE)

    # 2. Who it involves (partners are separate rows)
    owner_role = lookup(LK.OWNER_ROLE)

    # 3. Plan
    planned_start = models.DateField(null=True, blank=True)
    planned_finish = models.DateField(null=True, blank=True)
    # No longer used since 1.56; the column stays one release so an upgrade or a rollback runs without a gap.
    people_needed = people_estimate()

    # 4. Readiness: the Focal Point prepares (Draft / Needs completion) and submits (Ready to include); the
    #    leader approves (Leader Approved) or sends it back (Needs completion); the TMO includes it
    #    (In Master Plan) or sends it back (Needs completion).
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)

    # 5. The work group leader's decision on the task (links with other groups are reviewed link by link)
    approval = models.CharField(max_length=16, choices=Decision.choices, default="pending", db_index=True)
    approval_note = models.CharField(max_length=500, blank=True)
    approval_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approval_at = models.DateTimeField(null=True, blank=True)

    # 6. The TMO's latest decision: the reason when it sent the task back to the group
    tmo_note = models.CharField(max_length=500, blank=True)
    tmo_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    tmo_at = models.DateTimeField(null=True, blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    # When the task was last set to Ready to include (submitted to its leader, 1.40): the start of the
    # leader's waiting time on the pending approvals page.
    ready_at = models.DateTimeField(null=True, blank=True)

    # Progress of a task in the Master Plan (1.41), as approved by the TMO: the Focal Point asks for a change
    # (ProgressUpdate), the TMO approves it, and only then does it show here.
    class Progress(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"

    progress = models.CharField(max_length=12, choices=Progress.choices, default=Progress.NOT_STARTED)
    # The status shown (1.44, Reference data › Activity / Task statuses); `progress` is its phase.
    progress_status = models.ForeignKey(
        LookupValue, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        limit_choices_to={"list_key": "progress_status"},
    )  # fmt: skip
    progress_percent = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(100)])
    actual_start = models.DateField(null=True, blank=True)
    actual_finish = models.DateField(null=True, blank=True)
    progress_note = models.CharField(max_length=500, blank=True)
    progress_at = models.DateTimeField(null=True, blank=True)
    # 1.50: added by the TMO straight into the Master Plan (no leader review); the TMO may keep editing it
    # until its work starts.
    added_by_tmo = models.BooleanField(default=False, editable=False)
    # 1.50: created automatically when the partner group's leader approved a link with no task of theirs yet.
    created_from = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+", editable=False
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["work_group__code", "code"]

    def __str__(self) -> str:
        return f"{self.code} – {self.title}"

    def save(self, *args, **kwargs):
        default_status(self)
        if not self.code:
            prefix = f"{self.work_group.code}-T"
            numbers = [
                int(c.split("-T")[1])
                for c in Task.objects.filter(code__startswith=prefix).values_list("code", flat=True)
                if c.split("-T")[1].isdigit()
            ]
            self.code = f"{prefix}{(max(numbers) + 1) if numbers else 1:03d}"
        # Stamp the submission (1.40): the task becomes Ready to include (again).
        if self.status == self.Status.READY:
            before = Task.objects.filter(pk=self.pk).values_list("status", flat=True).first() if self.pk else None
            if before != self.Status.READY or self.ready_at is None:
                self.ready_at = timezone.now()
                if kwargs.get("update_fields") is not None:
                    kwargs["update_fields"] = {*kwargs["update_fields"], "ready_at"}
        super().save(*args, **kwargs)


class Activity(models.Model):
    """The detailed plan of a big task (sheet 4)."""

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="activities")
    order = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=200)

    class OwnerMode(models.TextChoices):
        """Who owns the activity (1.40)."""

        NONE = "none", "No owner"
        PERSON = "person", "One person"
        PEOPLE = "people", "Several people"
        GROUP = "group", "The whole work group"

    owner_mode = models.CharField(max_length=10, choices=OwnerMode.choices, default=OwnerMode.NONE)
    # One person: `owner`. Several people: `owner` is the first, `co_owners` the others. Whole group: every
    # member of the task's work group, so no names are stored.
    owner = models.ForeignKey(GroupMember, null=True, blank=True, on_delete=models.PROTECT, related_name="activities")
    co_owners = models.ManyToManyField(GroupMember, blank=True, related_name="co_owned_activities")
    start_date = models.DateField()
    finish_date = models.DateField()
    predecessors = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="successors")
    # Progress of the activity once its task is in the Master Plan (1.43): set by the group's Focal Point,
    # approved by the TMO (ProgressUpdate). The task's own progress is worked out from its activities.
    progress = models.CharField(max_length=12, choices=Task.Progress.choices, default=Task.Progress.NOT_STARTED)
    progress_status = models.ForeignKey(
        LookupValue, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        limit_choices_to={"list_key": "progress_status"},
    )  # fmt: skip
    progress_percent = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(100)])
    actual_start = models.DateField(null=True, blank=True)
    actual_finish = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["task", "order"]
        verbose_name_plural = "activities"

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    def save(self, *args, **kwargs):
        default_status(self)
        # Code that names only an owner (the seed, imports, older clients) means one person.
        if self.owner_id and self.owner_mode in (self.OwnerMode.NONE, self.OwnerMode.GROUP):
            self.owner_mode = self.OwnerMode.PERSON
        super().save(*args, **kwargs)

    @property
    def code(self) -> str:
        return f"{self.task.code}-A{self.order:02d}"

    def owners(self) -> list:
        """The named owners: the owner, then the co-owners (prefetch `co_owners` for lists)."""
        lead = [self.owner] if self.owner_id else []
        return lead + [m for m in self.co_owners.all() if m.id != self.owner_id]

    def owner_label(self) -> str:
        """How the owner reads in lists: a name, "Name + 2 more", "All of ICT", or ""."""
        if self.owner_mode == self.OwnerMode.GROUP:
            return f"All of {self.task.work_group.code}"
        people = self.owners()
        if not people:
            return ""
        return people[0].name + (f" + {len(people) - 1} more" if len(people) > 1 else "")


MAX_ROWS = 20  # partner groups per task


class TaskPartner(Reviewed):
    """
    Partner row: a partner group working with us on the task, its role, and what we need from it,
    when, and their task number agreed in the meeting. Up to twenty per task. The partner group's
    leader reviews it.
    """

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="partners")
    slot = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(MAX_ROWS)])
    work_group = models.ForeignKey(WorkGroup, on_delete=models.PROTECT, related_name="partner_in")
    role = lookup(LK.PARTNER_ROLE)
    need = models.CharField("what we need", max_length=300, blank=True)
    needed_when = lookup(LK.NEEDED)
    their_task_ref = models.CharField("their task", max_length=20, blank=True)
    their_task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="needed_by")

    # The task that was here when the leader rejected the link (1.58): it is taken off "their task", and kept
    # here so that the rejection still says what it was about.
    rejected_task_ref = models.CharField("rejected task", max_length=20, blank=True, default="", db_default="")

    people_needed = people_estimate()  # no longer used since 1.56 (as on Task)
    # The partner group's own dates for this request (Work Map). Private to that group; kept when the
    # requesting group saves its task again.
    plan_start = models.DateField(null=True, blank=True)
    plan_finish = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["task", "slot"]
        constraints = [models.UniqueConstraint(fields=["task", "work_group"], name="unique_partner_per_task")]

    def __str__(self) -> str:
        return f"{self.task.code} partner {self.work_group.code}"


MAX_EXTRA_FIELDS = 10  # additional fields per task (1.50.1: 10)


class TaskExtraField(models.Model):
    """
    Additional fields of a task (1.50): free name and text pairs, like tags, kept by the TMO for its own
    follow-up. Seen and changed only by the TMO and administrators.
    """

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="extra_fields")
    order = models.PositiveSmallIntegerField(default=1)
    name = models.CharField(max_length=60)
    value = models.CharField(max_length=1000, blank=True)

    class Meta:
        ordering = ["task", "order"]
        constraints = [models.UniqueConstraint(fields=["task", "name"], name="unique_extra_field_per_task")]

    def __str__(self) -> str:
        return f"{self.task.code} {self.name}"


class ProgressUpdate(models.Model):
    """
    A change to the progress of a task in the Master Plan, asked for by the group's Focal Point (or leader) and
    decided by the TMO (1.41). Approved, it is copied to the task; rejected, the task keeps what it had. A new
    request while one is waiting replaces it (the older one is marked withdrawn).
    """

    class Decision(models.TextChoices):
        PENDING = "pending", "Waiting for the TMO"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="progress_updates")
    progress = models.CharField(max_length=12, choices=Task.Progress.choices)
    progress_status = models.ForeignKey(LookupValue, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    progress_percent = models.PositiveSmallIntegerField(validators=[MaxValueValidator(100)])
    actual_start = models.DateField(null=True, blank=True)
    actual_finish = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    requested_at = models.DateTimeField(auto_now_add=True)
    decision = models.CharField(max_length=10, choices=Decision.choices, default=Decision.PENDING, db_index=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-requested_at", "-id"]

    def __str__(self) -> str:
        return f"{self.task.code} → {self.get_progress_display()} {self.progress_percent}% ({self.decision})"


class ProgressUpdateActivity(models.Model):
    """
    One activity's progress inside a progress change (1.43). The change's own progress, % and dates are the
    task's, worked out from its activities with these values; approved, both are copied.
    """

    update = models.ForeignKey(ProgressUpdate, on_delete=models.CASCADE, related_name="activity_rows")
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="progress_rows")
    progress = models.CharField(max_length=12, choices=Task.Progress.choices)
    progress_status = models.ForeignKey(LookupValue, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    progress_percent = models.PositiveSmallIntegerField(validators=[MaxValueValidator(100)])
    actual_start = models.DateField(null=True, blank=True)
    actual_finish = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["activity__order"]
        constraints = [models.UniqueConstraint(fields=["update", "activity"], name="one_row_per_activity")]

    def __str__(self) -> str:
        return f"{self.activity} → {self.get_progress_display()} {self.progress_percent}%"


class NotificationState(models.Model):
    """When the person last opened the action centre: items that arrived after it are marked new."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_state")
    seen_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user} saw notifications at {self.seen_at}"
