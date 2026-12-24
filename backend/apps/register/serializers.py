from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from apps.accounts import roles
from apps.masterdata.models import Direction, GroupMember, LookupValue, WorkGroup

from .models import MAX_ROWS, Activity, Decision, Task, TaskPartner
from .partner_tasks import unlink_rejected
from .services.checks import (
    PartnerData,
    activity_issues,
    check_task,
    is_ok,
    is_submitted,
    partner_issues,
    summary,
)
from .services.workdays import working_days
from .validation import activity_date_problems, clean_text, task_date_problems, task_ref_problem

LK = LookupValue.ListKey
MAX_PARTNERS = MAX_ROWS
REVIEW_READ_ONLY = ("review", "review_note", "review_date", "reviewed_at")


def ask_again(row: TaskPartner) -> None:
    """The link goes to the partner group's leader as a new request."""
    row.review, row.review_note, row.review_date = Decision.PENDING, "", None
    row.reviewed_by, row.reviewed_at, row.review_requested_at = None, None, timezone.now()
    row.rejected_task_ref = ""


def same_ask(row: TaskPartner, data: dict) -> bool:
    return (row.role, row.need, row.needed_when) == (data.get("role"), data.get("need", ""), data.get("needed_when"))


def asks_rejected_again(row: TaskPartner | None, data: dict) -> bool:
    """The form names the very task whose link was rejected, and changes nothing else in the request."""
    return bool(
        row is not None
        and row.review == Decision.REJECTED
        and row.rejected_task_ref
        and data.get("their_task_ref", "") == row.rejected_task_ref
        and same_ask(row, data)
    )


def is_direct(task) -> bool:
    return bool(task.owner_role_id) and task.owner_role.semantic == LookupValue.Semantic.DIRECT


def person(user) -> str:
    return (user.get_full_name() or user.get_username()) if user else ""


MAX_OWNERS = 20  # people owning one activity together


def lookup_field(list_key: str) -> serializers.PrimaryKeyRelatedField:
    return serializers.PrimaryKeyRelatedField(
        queryset=LookupValue.objects.filter(list_key=list_key), allow_null=True, required=False
    )


def task_by_number(ref: str) -> Task | None:
    ref = (ref or "").strip().upper()
    return Task.objects.filter(code=ref).first() if ref else None


class TaskRefSerializer(serializers.ModelSerializer):
    work_group_code = serializers.CharField(source="work_group.code", read_only=True)

    class Meta:
        model = Task
        fields = ["id", "code", "title", "status", "work_group_code"]


def back_links() -> set[tuple[int, int]]:
    """Every (task, their task) pair recorded in a partner row: one query."""
    return set(TaskPartner.objects.filter(their_task__isnull=False).values_list("task_id", "their_task_id"))


def _points_back(task_id: int, their_task_id: int | None, links: set[tuple[int, int]] | None) -> bool:
    if their_task_id is None:
        return False
    if links is None:
        links = back_links()
    return (their_task_id, task_id) in links


def partner_agreed(p: TaskPartner, links: set[tuple[int, int]] | None = None) -> bool:
    """
    The link is agreed: the partner group's leader approved it (1.51) and both registers record each
    other's task number (their task points back to ours).
    """
    return p.review == Decision.APPROVED and _points_back(p.task_id, p.their_task_id, links)


def _links_in(context: dict) -> set[tuple[int, int]]:
    """The back-links, read once per response (the context is shared by every row of a list)."""
    if "_back_links" not in context:
        context["_back_links"] = back_links()
    return context["_back_links"]


def partner_data(p: TaskPartner) -> PartnerData:
    return PartnerData(
        p.slot, p.work_group_id, p.work_group.code, p.role_id, p.need, p.needed_when_id, p.their_task_ref
    )


# ---- Partner rows ------------------------------------------------
class PartnerRowSerializer(serializers.ModelSerializer):
    """A partner row: partner group, role, what we need, when, their task."""

    work_group = serializers.PrimaryKeyRelatedField(queryset=WorkGroup.objects.all())
    work_group_code = serializers.CharField(source="work_group.code", read_only=True)
    role = lookup_field(LK.PARTNER_ROLE)
    needed_when = lookup_field(LK.NEEDED)
    need = serializers.CharField(max_length=300, allow_blank=True, required=False)
    their_task_ref = serializers.CharField(max_length=20, allow_blank=True, required=False)
    their_task_info = TaskRefSerializer(source="their_task", read_only=True)
    agreed = serializers.SerializerMethodField()
    issues = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()
    can_review = serializers.SerializerMethodField()

    class Meta:
        model = TaskPartner
        fields = [
            "id",
            "slot",
            "work_group",
            "work_group_code",
            "role",
            "need",
            "needed_when",
            "their_task_ref",
            "their_task_info",
            "rejected_task_ref",
            "agreed",
            "issues",
            "review",
            "review_note",
            "review_date",
            "reviewed_by_name",
            "reviewed_at",
            "can_review",
        ]
        read_only_fields = ["id", "slot", "rejected_task_ref", *REVIEW_READ_ONLY]

    def validate_their_task_ref(self, value: str) -> str:
        return value.strip().upper()

    def get_reviewed_by_name(self, obj) -> str:
        return person(obj.reviewed_by)

    def get_can_review(self, obj) -> bool:
        return roles.can_review_link(self.context["request"].user, obj.work_group_id)

    def get_agreed(self, obj) -> bool:
        return partner_agreed(obj, _links_in(self.context))

    def get_issues(self, obj) -> list[str]:
        return partner_issues(partner_data(obj), obj.task.work_group_id, is_submitted(obj.task.status))


# ---- Tasks -------------------------------------------------------------------
class TaskListSerializer(serializers.ModelSerializer):
    """Light representation for tables."""

    work_group_code = serializers.CharField(source="work_group.code", read_only=True)
    approval = serializers.SerializerMethodField()
    partner_codes = serializers.SerializerMethodField()
    activity_count = serializers.SerializerMethodField()
    duration_days = serializers.SerializerMethodField()
    check_summary = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id",
            "code",
            "title",
            "description",
            "priority",
            "work_group",
            "work_group_code",
            "status",
            "direction",
            "workstream",
            "sub_objective",
            "owner_role",
            "planned_start",
            "planned_finish",
            "duration_days",
            "partner_codes",
            "activity_count",
            "check_summary",
            "approval",
        ]

    def get_approval(self, obj) -> str | None:
        return obj.approval

    def get_partner_codes(self, obj) -> list[str]:
        return [p.work_group.code for p in obj.partners.all()]

    def get_activity_count(self, obj) -> int:
        return len(obj.activities.all())

    def get_duration_days(self, obj) -> int | None:
        return working_days(obj.planned_start, obj.planned_finish)

    def get_check_summary(self, obj) -> dict:
        return summary(check_task(obj))


def _progress_rights(user, task) -> tuple[bool, bool]:
    from .progress import can_decide, can_request

    return can_request(user, task), task.status == Task.Status.IN_MASTER_PLAN and can_decide(user)


# ---- Additional fields (1.50): name and text pairs the TMO keeps on a task -------------------------------
class ExtraFieldSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=60)
    value = serializers.CharField(max_length=1000, allow_blank=True, required=False, default="")

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Give the field a name.")
        return value

    def validate_value(self, value: str) -> str:
        return (value or "").strip()


def check_extra_fields(rows: list[dict]) -> list[dict]:
    """At most MAX_EXTRA_FIELDS, each name once (whatever its case)."""
    from .models import MAX_EXTRA_FIELDS

    if len(rows) > MAX_EXTRA_FIELDS:
        raise serializers.ValidationError(f"A task can have up to {MAX_EXTRA_FIELDS} additional fields.")
    seen: set[str] = set()
    for row in rows:
        key = row["name"].lower()
        if key in seen:
            raise serializers.ValidationError(f"“{row['name']}” is named twice: use each field name once.")
        seen.add(key)
    return rows


class ExtraFieldsSerializer(serializers.Serializer):
    fields = ExtraFieldSerializer(many=True)

    def validate_fields(self, rows: list[dict]) -> list[dict]:
        return check_extra_fields(rows)


class TaskSerializer(serializers.ModelSerializer):
    """
    A task with its partner rows (up to twenty: the groups that enable or support it). The form saves
    them in one request. A Direct task also carries its leader's approval.
    """

    status_label = serializers.CharField(source="progress_status.value", read_only=True, default="")

    work_group = serializers.PrimaryKeyRelatedField(queryset=WorkGroup.objects.filter(is_active=True))
    work_group_code = serializers.CharField(source="work_group.code", read_only=True)
    direction = serializers.PrimaryKeyRelatedField(queryset=Direction.objects.all(), allow_null=True, required=False)
    workstream = lookup_field(LK.WORKSTREAM)
    sub_objective = lookup_field(LK.SUB_OBJECTIVE)
    owner_role = lookup_field(LK.OWNER_ROLE)
    status = serializers.ChoiceField(choices=Task.Status.choices, required=False)
    partners = PartnerRowSerializer(many=True, required=False)
    # 1.50.3: the TMO's additional fields, given with the task (the TMO and administrators only).
    extra_fields = ExtraFieldSerializer(many=True, required=False, write_only=True)

    duration_days = serializers.SerializerMethodField()
    activity_count = serializers.SerializerMethodField()
    checks = serializers.SerializerMethodField()
    check_summary = serializers.SerializerMethodField()
    access = serializers.SerializerMethodField()
    updated_by_name = serializers.SerializerMethodField()
    approval_by_name = serializers.SerializerMethodField()
    approval_needed = serializers.SerializerMethodField()
    tmo_by_name = serializers.SerializerMethodField()
    added_by_tmo = serializers.BooleanField(read_only=True)
    created_from_info = TaskRefSerializer(source="created_from", read_only=True)

    class Meta:
        model = Task
        fields = [
            "id",
            "code",
            "work_group",
            "work_group_code",
            "title",
            "description",
            "priority",
            "direction",
            "workstream",
            "sub_objective",
            "owner_role",
            "partners",
            "extra_fields",
            "planned_start",
            "planned_finish",
            "duration_days",
            "activity_count",
            "status",
            "approval",
            "approval_note",
            "approval_by_name",
            "approval_at",
            "approval_needed",
            "tmo_note",
            "tmo_by_name",
            "tmo_at",
            "progress",
            "progress_status",
            "status_label",
            "progress_percent",
            "actual_start",
            "actual_finish",
            "checks",
            "check_summary",
            "access",
            "added_by_tmo",
            "created_from_info",
            "created_at",
            "updated_at",
            "updated_by_name",
        ]
        read_only_fields = [
            "code",
            "created_at",
            "updated_at",
            "approval",
            "approval_note",
            "approval_at",
            "tmo_note",
            "tmo_at",
            # Plan progress (1.41) changes only through the TMO-approved requests on the Plan progress page.
            "progress",
            "progress_status",
            "progress_percent",
            "actual_start",
            "actual_finish",
        ]

    # --- read helpers ---------------------------------------------------
    def _issues(self, obj):
        cache = self.context.setdefault("_issues", {})
        if obj.pk not in cache:
            cache[obj.pk] = check_task(obj)
        return cache[obj.pk]

    def get_duration_days(self, obj) -> int | None:
        return working_days(obj.planned_start, obj.planned_finish)

    def get_activity_count(self, obj) -> int:
        return obj.activities.count() if obj.pk else 0

    def get_checks(self, obj) -> list[dict]:
        return [i.as_dict() for i in self._issues(obj)]

    def get_check_summary(self, obj) -> dict:
        return summary(self._issues(obj))

    def get_access(self, obj) -> dict:
        user = self.context["request"].user
        return {
            "can_edit": roles.can_edit_task(user, obj),
            "can_delete": roles.can_delete_task(user, obj),
            "transitions": roles.allowed_transitions(user, obj),
            "can_approve": roles.can_approve_task(user, obj),
            # 1.42: "in_master_plan" (locked until the TMO sends it back) or "started" (Admin only), or "".
            "locked": roles.lock_reason(obj),
            # 1.43: may update the progress of this task's activities (sent to the TMO); may approve it.
            "can_progress": _progress_rights(user, obj)[0],
            "can_decide_progress": _progress_rights(user, obj)[1],
            # 1.50: the Additional fields tab (the TMO and administrators).
            "can_extra_fields": roles.keeps_extra_fields(user),
        }

    def get_approval_by_name(self, obj) -> str:
        return person(obj.approval_by)

    def get_tmo_by_name(self, obj) -> str:
        return person(obj.tmo_by)

    def get_approval_needed(self, obj) -> bool:
        """Every task goes to its work group leader once it is Ready to include (links are reviewed per link)."""
        return True

    def get_updated_by_name(self, obj) -> str:
        u = obj.updated_by
        return (u.get_full_name() or u.get_username()) if u else ""

    # --- validation -----------------------------------------------------
    def validate_partners(self, value):
        if len(value) > MAX_PARTNERS:
            raise serializers.ValidationError(f"A task can have up to {MAX_PARTNERS} partner groups.")
        if any(p.get("work_group") is None for p in value):
            raise serializers.ValidationError("Choose the partner group in every partner row.")
        groups = [p["work_group"].id for p in value]
        if len(set(groups)) != len(groups):
            raise serializers.ValidationError("Name each partner group once.")
        return value

    def validate_title(self, value):
        return clean_text(value, "The task", 3)

    def validate_description(self, value):
        # Line breaks are kept (a description may list points); spaces at line ends and blank runs are not.
        lines = [line.rstrip() for line in (value or "").strip().splitlines()]
        text = "\n".join(lines)
        while "\n\n\n" in text:
            text = text.replace("\n\n\n", "\n\n")
        return text

    def _field_problems(self, attrs, wg) -> dict:
        """Dates, task numbers and groups: refused on save; the live check shows them as errors instead."""
        inst = self.instance
        start = attrs.get("planned_start", inst.planned_start if inst else None)
        finish = attrs.get("planned_finish", inst.planned_finish if inst else None)
        changed = bool(inst) and (start != inst.planned_start or finish != inst.planned_finish)
        out = task_date_problems(start, finish, inst, changed)
        sub = attrs.get("sub_objective", inst.sub_objective if inst else None)
        if sub is not None and sub.work_group_id and wg and sub.work_group_id != wg.id:
            # Sub-objectives belong to one work group; the form offers only the task's own.
            out["sub_objective"] = f"This sub-objective belongs to {sub.work_group.code}. Pick one of {wg.code}'s."
        before_rows = {p.work_group_id: p for p in inst.partners.select_related("role", "needed_when")} if inst else {}
        before_groups = set(before_rows)
        msgs: dict[str, list[str]] = {"partners": []}
        for i, p in enumerate(attrs.get("partners", []), start=1):
            g = p["work_group"]
            if not g.is_active and g.id not in before_groups:
                msgs["partners"].append(f"Partner {i}: {g.code} is no longer an active work group.")
            if problem := task_ref_problem(p.get("their_task_ref", "")):
                msgs["partners"].append(f"Partner {i}: {problem}.")
            old = before_rows.get(g.id)
            if asks_rejected_again(old, p) and not (changed and old.review_date):
                msgs["partners"].append(
                    f"Partner {i}: the {g.code} leader rejected the link with {old.rejected_task_ref}. Choose another "
                    "task of theirs or none; to ask for this one again, change what you need or when."
                )
        out.update({k: v for k, v in msgs.items() if v})
        return out

    def validate_extra_fields(self, rows: list[dict]) -> list[dict]:
        user = self.context["request"].user
        if rows and not roles.keeps_extra_fields(user):
            raise serializers.ValidationError("Additional fields are private to the TMO and administrators.")
        return check_extra_fields(rows) if rows else []

    def validate(self, attrs):
        user = self.context["request"].user
        wg = attrs.get("work_group") or (self.instance.work_group if self.instance else None)
        problems = self._field_problems(attrs, wg)
        if self.context.get("live_check"):
            # The check already reports a finish before the start and badly written task numbers.
            self.live_problems = {k: v for k, v in problems.items() if k != "partners"}
            if "Planned finish must be on or after" in str(self.live_problems.get("planned_finish", "")):
                self.live_problems.pop("planned_finish")
        elif problems:
            raise serializers.ValidationError(problems)
        if self.instance and "work_group" in attrs and attrs["work_group"] != self.instance.work_group:
            raise serializers.ValidationError({"work_group": "A task cannot move to another work group."})
        d = attrs.get("direction")
        if d and wg and d.work_group_id != wg.id:
            raise serializers.ValidationError({"direction": "Pick a direction of the task's own work group."})
        if wg and any(p["work_group"].id == wg.id for p in attrs.get("partners", [])):
            raise serializers.ValidationError({"partners": "A partner must be another work group."})
        new_status = attrs.get("status")
        # 1.50: the TMO adds a task straight into the Master Plan (no leader review).
        self.direct_to_plan = bool(
            not self.instance
            and new_status == Task.Status.IN_MASTER_PLAN
            and (roles.is_tmo(user) or roles.is_admin(user))
        )
        if new_status and not self.direct_to_plan:
            current = self.instance.status if self.instance else Task.Status.DRAFT
            if new_status == Task.Status.IN_MASTER_PLAN and current != Task.Status.IN_MASTER_PLAN:
                raise serializers.ValidationError({"status": "Only the TMO includes tasks in the Master Plan."})
            if new_status != current:
                probe = self.instance or Task(work_group=wg, status=Task.Status.DRAFT)
                if new_status not in roles.allowed_transitions(user, probe) and not (
                    not self.instance and new_status == Task.Status.DRAFT
                ):
                    raise serializers.ValidationError({"status": "You cannot set this readiness status."})
                if new_status in (Task.Status.LEADER_APPROVED, Task.Status.IN_MASTER_PLAN) and not roles.is_admin(user):
                    raise serializers.ValidationError({"status": "The leader and then the TMO decide on this status."})
                if new_status == Task.Status.READY:
                    # 1.50: "Their task" may stay empty; the partner leader's approval then creates it.
                    # Submitted (again): the leader decides on this version.
                    attrs.update(approval="pending", approval_note="", approval_by=None, approval_at=None)
        return attrs

    # --- write ----------------------------------------------------------
    @transaction.atomic
    def create(self, validated_data):
        partners = validated_data.pop("partners", [])
        extra = validated_data.pop("extra_fields", None)
        if getattr(self, "direct_to_plan", False):
            user, now = self.context["request"].user, timezone.now()
            validated_data.update(
                status=Task.Status.IN_MASTER_PLAN,
                added_by_tmo=True,
                approval=Decision.APPROVED,
                approval_note="Added directly to the Master Plan by the TMO (no leader review).",
                approval_by=user,
                approval_at=now,
                tmo_note="",
                tmo_by=user,
                tmo_at=now,
            )
        task = Task.objects.create(**validated_data)
        self._save_partners(task, partners)
        if extra:
            self._save_extra_fields(task, extra)
        if task.added_by_tmo and not is_ok(check_task(task)):
            # The same bar as including a task: its check must be OK (rolled back with the transaction).
            problems = [i.message for i in check_task(task) if i.level == "error"]
            raise serializers.ValidationError(
                {"status": "Complete the task before adding it to the Master Plan: " + "; ".join(problems[:5])}
            )
        return task

    @transaction.atomic
    def update(self, instance, validated_data):
        partners = validated_data.pop("partners", None)
        # Additional fields change on the task's own tab (audited there), not through the task form.
        validated_data.pop("extra_fields", None)
        dates = (instance.planned_start, instance.planned_finish)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        # The leader's decision is reset when the task is submitted again (status Ready, see validate()),
        # so a rejection or a question stays visible while the Focal Point completes the task.
        instance.save()
        if partners is not None:
            self._save_partners(instance, partners)
        if (instance.planned_start, instance.planned_finish) != dates:
            # 1.55: a partner leader said "not now, from this date". New dates are a new request to them, about
            # the same task of theirs as before.
            for row in instance.partners.filter(review=Decision.REJECTED, review_date__isnull=False):
                if not row.their_task_ref and (theirs := task_by_number(row.rejected_task_ref)):
                    row.their_task_ref, row.their_task = theirs.code, theirs
                ask_again(row)
                row.save()
        unlink_rejected(instance, self.context["request"].user)
        getattr(instance, "_prefetched_objects_cache", {}).pop("partners", None)
        return instance

    @staticmethod
    def _save_extra_fields(task, rows):
        from .models import TaskExtraField

        task.extra_fields.all().delete()
        TaskExtraField.objects.bulk_create(
            [
                TaskExtraField(task=task, order=i, name=r["name"], value=r.get("value", ""))
                for i, r in enumerate(rows, 1)
            ]
        )

    @staticmethod
    def _save_partners(task, partners):
        """
        Save the partner rows of the form. Each partner group's leader is asked once (1.58): when the group is
        added, or when "their task" becomes another task. Saving the task again, or rewording what is needed,
        does not ask a leader who has approved. After a rejection, changing the request asks again.
        The rows are kept, not created anew, so a waiting request stays the same one for its leader.
        """
        before = {
            p.work_group_id: p
            for p in TaskPartner.objects.select_for_update(of=("self",))
            .select_related("role", "needed_when", "their_task")
            .filter(task=task)
        }
        TaskPartner.objects.filter(task=task).exclude(work_group__in=[p["work_group"] for p in partners]).delete()
        for i, p in enumerate(partners, start=1):
            row = before.get(p["work_group"].id)
            ref = p.get("their_task_ref", "")
            if row is None:
                row = TaskPartner(task=task, work_group=p["work_group"])
            else:
                if asks_rejected_again(row, p):
                    ref = ""  # rejected while the form was open: it stays rejected, and unlinked
                elif not ref and row.their_task_id and row.their_task.created_from_id == task.id:
                    ref = row.their_task_ref  # created by the approval while the form was open
                changed = ref != row.their_task_ref
                if changed or (row.review != Decision.APPROVED and not same_ask(row, p)):
                    # A request still waiting keeps its place in the queue unless it is about another task.
                    since = row.review_requested_at
                    waiting = row.review == Decision.PENDING and not changed
                    ask_again(row)
                    if waiting:
                        row.review_requested_at = since
            row.slot = i
            row.role, row.need, row.needed_when = p.get("role"), p.get("need", ""), p.get("needed_when")
            row.their_task_ref, row.their_task = ref, task_by_number(ref)
            row.save()

    def build_unsaved(self):
        """
        For the live check: an unsaved task and its partner rows from the form data. Partners left out
        of the data are None (read from the saved task).
        """
        data = dict(self.validated_data)
        partners = data.pop("partners", None)
        data.pop("extra_fields", None)
        task = Task(**data)
        if self.instance:
            task.pk, task.id, task.code = self.instance.pk, self.instance.pk, self.instance.code
            for f in Task._meta.concrete_fields:
                if f.name not in data and f.name not in ("id", "code"):
                    setattr(task, f.attname, getattr(self.instance, f.attname))
        rows = (
            [
                PartnerData(
                    i,
                    p["work_group"].id,
                    p["work_group"].code,
                    p["role"].id if p.get("role") else None,
                    p.get("need", ""),
                    p["needed_when"].id if p.get("needed_when") else None,
                    p.get("their_task_ref", ""),
                )
                for i, p in enumerate(partners or [], start=1)
            ]
            if partners is not None or not self.instance
            else None
        )
        return task, rows


class ParentTaskMixin:
    """Validates that the user may edit the parent task of an activity."""

    def validate_task(self, task):
        user = self.context["request"].user
        if not roles.can_edit_task(user, task):
            raise serializers.ValidationError("You cannot change this task.")
        if self.instance and self.instance.task_id != task.id:
            raise serializers.ValidationError("A record cannot move to another task.")
        return task


class ActivitySerializer(ParentTaskMixin, serializers.ModelSerializer):
    status_label = serializers.CharField(source="progress_status.value", read_only=True, default="")
    code = serializers.CharField(read_only=True)
    owner = serializers.PrimaryKeyRelatedField(queryset=GroupMember.objects.all(), allow_null=True, required=False)
    # Ownership (1.40): none, one person, several people (`owners`, the first is `owner`) or the whole group.
    owner_mode = serializers.ChoiceField(choices=Activity.OwnerMode.choices, required=False)
    owners = serializers.PrimaryKeyRelatedField(
        queryset=GroupMember.objects.all(), many=True, required=False, write_only=True
    )
    owner_ids = serializers.SerializerMethodField()
    owner_names = serializers.SerializerMethodField()
    owner_name = serializers.SerializerMethodField()
    owner_group = serializers.SerializerMethodField()
    task_code = serializers.CharField(source="task.code", read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)
    task_status = serializers.CharField(source="task.status", read_only=True)
    # For the Workload by owner page (1.39): the task's priority, workstream and direction, and the owner's
    # place in the group.
    task_priority = serializers.CharField(source="task.priority", read_only=True)
    task_workstream = serializers.CharField(source="task.workstream.value", read_only=True, default="")
    task_direction = serializers.CharField(source="task.direction.code", read_only=True, default="")
    owner_type = serializers.CharField(source="owner.member_type", read_only=True, default="")
    owner_job_title = serializers.CharField(source="owner.job_title", read_only=True, default="")
    work_group = serializers.IntegerField(source="task.work_group_id", read_only=True)
    work_group_code = serializers.CharField(source="task.work_group.code", read_only=True)
    predecessors = serializers.PrimaryKeyRelatedField(queryset=Activity.objects.all(), many=True, required=False)
    duration_days = serializers.SerializerMethodField()
    issues = serializers.SerializerMethodField()

    class Meta:
        model = Activity
        fields = [
            "id",
            "task",
            "code",
            "order",
            "name",
            "owner",
            "owner_mode",
            "owners",
            "owner_ids",
            "owner_names",
            "owner_name",
            "owner_group",
            "task_code",
            "task_title",
            "task_status",
            "task_priority",
            "task_workstream",
            "task_direction",
            "owner_type",
            "owner_job_title",
            "work_group",
            "work_group_code",
            "start_date",
            "finish_date",
            "duration_days",
            "predecessors",
            "issues",
            "progress",
            "progress_status",
            "status_label",
            "progress_percent",
            "actual_start",
            "actual_finish",
        ]
        # Progress (1.43) changes only through a TMO-approved progress change.
        read_only_fields = ["order", "progress", "progress_status", "progress_percent", "actual_start", "actual_finish"]

    def get_duration_days(self, obj) -> int | None:
        return working_days(obj.start_date, obj.finish_date)

    def get_issues(self, obj) -> list[str]:
        return activity_issues(obj, obj.task.planned_start, obj.task.planned_finish)

    def get_owner_ids(self, obj) -> list[int]:
        return [m.id for m in obj.owners()]

    def get_owner_names(self, obj) -> list[str]:
        return [m.name for m in obj.owners()]

    def get_owner_name(self, obj) -> str:
        return obj.owner_label()

    def get_owner_group(self, obj) -> str:
        if obj.owner_mode == Activity.OwnerMode.GROUP:
            return obj.task.work_group.code
        return obj.owner.work_group.code if obj.owner_id else ""

    def _ownership(self, attrs, task):
        """
        Settle the mode and the people. Old clients send only `owner`: one person, or none. `owners` names the
        people for "one person" (exactly one) and "several people" (two or more, the first is the owner).
        """
        inst = self.instance
        if "owner_mode" not in attrs and "owners" not in attrs:
            if "owner" not in attrs:
                return None  # ownership unchanged
            # Old clients send only `owner`: one person, or none.
            owner = attrs["owner"]
            mode, people = (Activity.OwnerMode.PERSON, [owner]) if owner else (Activity.OwnerMode.NONE, [])
        else:
            mode = attrs.get("owner_mode") or (inst.owner_mode if inst else None)
            people = attrs["owners"] if "owners" in attrs else ([attrs["owner"]] if attrs.get("owner") else None)
            if people is None:
                people = inst.owners() if inst else []
            people = list(dict.fromkeys(people))  # each person once, in the order given
            if mode is None:
                mode = Activity.OwnerMode.PEOPLE if len(people) > 1 else Activity.OwnerMode.PERSON if people else "none"
        if mode in (Activity.OwnerMode.NONE, Activity.OwnerMode.GROUP):
            return mode, []
        if mode == Activity.OwnerMode.PERSON and len(people) != 1:
            raise serializers.ValidationError({"owners": "Pick the person who owns this activity."})
        if mode == Activity.OwnerMode.PEOPLE and len(people) < 2:
            raise serializers.ValidationError({"owners": "Pick at least two people, or choose One person."})
        if len(people) > MAX_OWNERS:
            raise serializers.ValidationError({"owners": f"Up to {MAX_OWNERS} people own an activity."})
        before = {m.id for m in inst.owners()} if inst else set()
        for m in people:
            if m.work_group_id != task.work_group_id:
                own, theirs = task.work_group.code, m.work_group.code
                who = "a member" if len(people) == 1 else "members"
                raise serializers.ValidationError({"owners": f"{m.name} is a member of {theirs}. Pick {who} of {own}."})
            if not m.is_active and m.id not in before:
                raise serializers.ValidationError({"owners": f"{m.name} is no longer active. Pick another member."})
        return mode, people

    def validate_name(self, value):
        return clean_text(value, "The activity", 3)

    def validate(self, attrs):
        inst = self.instance
        task = attrs.get("task") or inst.task
        try:
            self._settled = self._ownership(attrs, task)
        except serializers.ValidationError as exc:
            # Old clients name the field "owner": answer on the field they sent.
            if "owner" in attrs and "owners" not in attrs and "owner_mode" not in attrs:
                raise serializers.ValidationError({"owner": exc.detail["owners"]}) from exc
            raise
        attrs.pop("owners", None)
        preds = attrs["predecessors"] if "predecessors" in attrs else (list(inst.predecessors.all()) if inst else [])
        if len(preds) > 2:
            raise serializers.ValidationError({"predecessors": "Up to two predecessors (Predecessor 1 and 2)."})
        for p in preds:
            if p.task_id != task.id:
                raise serializers.ValidationError({"predecessors": "Predecessors must be activities of the same task."})
            if self.instance and p.id == self.instance.id:
                raise serializers.ValidationError({"predecessors": "An activity cannot precede itself."})
        start = attrs.get("start_date", inst.start_date if inst else None)
        finish = attrs.get("finish_date", inst.finish_date if inst else None)
        problems = activity_date_problems(start, finish, task, preds, inst)
        if problems:
            raise serializers.ValidationError(problems)
        return attrs

    def _apply_owners(self, data):
        settled = getattr(self, "_settled", None)
        if settled is None:
            return None
        mode, people = settled
        data["owner_mode"] = mode
        data["owner"] = people[0] if people else None
        return people[1:]

    @transaction.atomic
    def create(self, validated_data):
        task = validated_data["task"]
        last = task.activities.order_by("-order").values_list("order", flat=True).first() or 0
        validated_data["order"] = last + 1
        co = self._apply_owners(validated_data)
        activity = super().create(validated_data)
        activity.co_owners.set(co or [])
        return activity

    @transaction.atomic
    def update(self, instance, validated_data):
        co = self._apply_owners(validated_data)
        activity = super().update(instance, validated_data)
        if co is not None:
            activity.co_owners.set(co)
        return activity


# ---- Links page (read only: rows are edited in the task form) -----------------
class PartnerLinkSerializer(PartnerRowSerializer):
    task_ref = TaskRefSerializer(source="task", read_only=True)
    task = serializers.IntegerField(source="task_id", read_only=True)

    class Meta(PartnerRowSerializer.Meta):
        fields = ["task", "task_ref", *PartnerRowSerializer.Meta.fields]


class TransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Task.Status.choices)
    # The reason when the TMO sends a task back to the group.
    note = serializers.CharField(max_length=500, allow_blank=True, required=False, default="")

    def validate_note(self, value):
        return " ".join(value.split())


class DecisionSerializer(serializers.Serializer):
    """
    A leader's decision, on a task of the group or on a link with another group: Approve or Reject, with a
    reason when needed (1.20). Rejecting a link may say from when the group can do it (1.55). Decisions saved
    earlier as "clarification" or "change timeline" stay readable.
    """

    decision = serializers.ChoiceField(choices=[(Decision.APPROVED, "Approve"), (Decision.REJECTED, "Reject")])
    note = serializers.CharField(max_length=500, allow_blank=True, required=False, default="")

    proposed_date = serializers.DateField(required=False, allow_null=True, default=None)

    def validate(self, attrs):
        attrs["note"] = " ".join(attrs["note"].split())
        if not self.context.get("link") or attrs["decision"] != Decision.REJECTED:
            attrs["proposed_date"] = None
        if attrs["proposed_date"] and attrs["proposed_date"] < timezone.localdate():
            raise serializers.ValidationError({"proposed_date": "Give a date from today on."})
        return attrs


class TaskDirectorySerializer(serializers.ModelSerializer):
    """Just enough to pick another group's task number when recording a link."""

    work_group_code = serializers.CharField(source="work_group.code", read_only=True)

    class Meta:
        model = Task
        fields = ["id", "code", "title", "work_group", "work_group_code"]


class SharedTaskSerializer(serializers.ModelSerializer):
    """
    Another work group's task as a team user sees it: identity, description and dates (so a partner group
    understands what it is asked for), plus only the partner rows between that task and the user's own
    work group(s).
    """

    work_group_code = serializers.CharField(source="work_group.code", read_only=True)
    limited = serializers.SerializerMethodField()
    shared = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id",
            "code",
            "title",
            "description",
            "status",
            "work_group",
            "work_group_code",
            "planned_start",
            "planned_finish",
            "limited",
            "shared",
        ]

    def get_limited(self, obj) -> bool:
        return True

    def get_shared(self, obj) -> dict:
        groups = roles.view_group_ids(self.context["request"].user)
        ctx = self.context
        partners = TaskPartner.objects.select_related(
            "task__work_group", "work_group", "their_task__work_group"
        ).filter(Q(task=obj, work_group__in=groups) | Q(their_task=obj, task__work_group__in=groups))
        return {"partners": PartnerLinkSerializer(partners, many=True, context=ctx).data}
