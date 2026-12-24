"""
Roles and the rules of who may do what.

Roles are Django groups, assigned on User access (or in the admin site). Every permission decision in the API goes
through the functions below, which keeps the rules in one place and testable.

  Admin           everything, including users and master data
  TMO Officer     reads every register, includes Ready tasks in the Master Plan, maintains master data
  Global Viewer   reads every register and the Master Plan (for example the Committee)

  Three roles per work group, created, renamed and removed with it (a user may hold roles of several groups):
  <CODE> Team Leader       one holder per group (for example "HCM Team Leader"). Full control of the
                           group's register (as the Focal Point), plus governance:
                           - the group's tasks that are Ready to include: approve (-> Leader Approved), or
                             reject (-> Needs completion), with a reason when needed;
                           - other groups' Direct and Enable / Support tasks that involve the group (their
                             partner rows naming it): approve or reject;
                           - the group's member list (types and contact details);
                           - naming a delegate who decides in their place while they are away (1.24).
                           Kept in step with Configuration → Work groups → Leader (apps/masterdata/leaders.py).
  <CODE> Team Focal Point  creates the group's tasks; edits and deletes them while they are Draft or Needs
                           completion; submits them (Ready to include) and may withdraw them before the
                           leader decides. (Named "<CODE> Team Coordinator" in 1.16 to 1.18.)
  <CODE> Team Member       reads the group's whole register; changes nothing.

  Every group role sees ONLY its own register in full; of other groups it sees just the shared part
  (tasks linked to its own by a partner row, in a short form). No Master Plan.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from apps.register.models import Task

ADMIN = "Admin"
TMO = "TMO Officer"
VIEWER = "Global Viewer"
FIXED_ROLES = [ADMIN, TMO, VIEWER]
LEADER_SUFFIX = " Team Leader"
TEAM_SUFFIX = " Team Focal Point"  # maintains the register ("HR Team" before 1.16, "HR Team Coordinator" to 1.18)
MEMBER_SUFFIX = " Team Member"
GROUP_SUFFIXES = (LEADER_SUFFIX, TEAM_SUFFIX, MEMBER_SUFFIX)
# Roles from earlier versions; setup_roles removes them (their users were moved by migrations).
LEGACY_ROLES = ["Group Lead", "Group Editor"]

DRAFT, NEEDS, READY, APPROVED, IN_PLAN = "draft", "needs_completion", "ready", "leader_approved", "in_master_plan"
ORDER = [DRAFT, NEEDS, READY, APPROVED, IN_PLAN]
# The group changes a task only while it prepares it; after it is submitted the leader, then the TMO, decide.
EDITABLE = (DRAFT, NEEDS)
NOT_STARTED = "not_started"  # Task.Progress (1.41)


def is_started(task) -> bool:
    """Work on the task has started (In progress or Completed, approved by the TMO): locked for everyone but Admin."""
    return getattr(task, "progress", NOT_STARTED) != NOT_STARTED


def lock_reason(task) -> str:
    """Why a task can no longer be changed by its group, or "" (1.42)."""
    if is_started(task):
        return "started"
    if task.status == IN_PLAN:
        return "in_master_plan"
    return ""


def team_role_name(work_group_code: str) -> str:
    return f"{work_group_code}{TEAM_SUFFIX}"


def leader_role_name(work_group_code: str) -> str:
    return f"{work_group_code}{LEADER_SUFFIX}"


def member_role_name(work_group_code: str) -> str:
    return f"{work_group_code}{MEMBER_SUFFIX}"


def group_role_names(work_group_code: str) -> list[str]:
    """The three roles of a work group: leader, coordinator, member."""
    return [leader_role_name(work_group_code), team_role_name(work_group_code), member_role_name(work_group_code)]


def _ids_for(user, suffix: str, attr: str) -> set[int]:
    if not user or not user.is_authenticated:
        return set()
    cached = getattr(user, attr, None)
    if cached is None:
        from apps.masterdata.models import WorkGroup

        codes = {name[: -len(suffix)] for name in roles_of(user) if name.endswith(suffix)}
        cached = set(WorkGroup.objects.filter(code__in=codes).values_list("id", flat=True)) if codes else set()
        setattr(user, attr, cached)
    return cached


def roles_of(user) -> set[str]:
    if not user or not user.is_authenticated:
        return set()
    cached = getattr(user, "_role_cache", None)
    if cached is None:
        # Read from prefetch_related("groups") when the caller did that (lists of users), else one query.
        prefetched = getattr(user, "_prefetched_objects_cache", {}).get("groups")
        names = [g.name for g in prefetched] if prefetched is not None else user.groups.values_list("name", flat=True)
        cached = set(names)
        if user.is_superuser:
            cached.add(ADMIN)
        user._role_cache = cached
    return cached


def led_group_ids(user) -> set[int]:
    """IDs of the work groups the user leads (their "<CODE> Team Leader" roles)."""
    return _ids_for(user, LEADER_SUFFIX, "_lead_cache")


def is_leader(user) -> bool:
    return bool(led_group_ids(user))


def delegated_group_ids(user) -> set[int]:
    """IDs of the work groups whose leader named the user as delegate, for today (see LeaderDelegation)."""
    if not user or not user.is_authenticated:
        return set()
    cached = getattr(user, "_delegate_cache", None)
    if cached is None:
        from .models import LeaderDelegation

        cached = set(LeaderDelegation.active().filter(delegate=user).values_list("work_group_id", flat=True))
        user._delegate_cache = cached
    return cached


def decide_group_ids(user) -> set[int]:
    """
    IDs of the work groups the user decides for: the groups they lead, and the groups whose leader named
    them as delegate for today. Deciding means approving or rejecting the group's tasks that are Ready to
    include and the links other groups record with it; a delegate does not edit the register.
    """
    return led_group_ids(user) | delegated_group_ids(user)


def team_codes(user) -> set[str]:
    """Codes of the work groups whose coordinator role the user holds."""
    return {name[: -len(TEAM_SUFFIX)] for name in roles_of(user) if name.endswith(TEAM_SUFFIX)}


def work_group_ids(user) -> set[int]:
    """IDs of the work groups whose register the user maintains: coordinator or leader."""
    return _ids_for(user, TEAM_SUFFIX, "_team_cache") | led_group_ids(user)


def member_group_ids(user) -> set[int]:
    """IDs of the work groups the user reads as a Team Member (read-only)."""
    return _ids_for(user, MEMBER_SUFFIX, "_member_cache")


def view_group_ids(user) -> set[int]:
    """IDs of the work groups whose register the user reads in full: leader, coordinator, member or delegate."""
    return work_group_ids(user) | member_group_ids(user) | delegated_group_ids(user)


def is_admin(user) -> bool:
    return ADMIN in roles_of(user)


def is_tmo(user) -> bool:
    return TMO in roles_of(user)


def keeps_extra_fields(user) -> bool:
    """The TMO's additional fields on tasks: the TMO role and administrators (who see everything, 1.52)."""
    return is_tmo(user) or is_admin(user)


def sees_all(user) -> bool:
    """Administrators, the TMO and viewers read every register; teams see only their own."""
    return bool(roles_of(user) & {ADMIN, TMO, VIEWER})


def can_view_master_plan(user) -> bool:
    return sees_all(user)


def can_manage_master_data(user) -> bool:
    return bool(roles_of(user) & {ADMIN, TMO})


def can_view_audit(user) -> bool:
    return bool(roles_of(user) & {ADMIN, TMO, VIEWER})


def _member(user, work_group: int | None) -> bool:
    return work_group is not None and work_group in work_group_ids(user)


def can_create_task(user, work_group: int | None) -> bool:
    return is_admin(user) or _member(user, work_group)


def can_edit_task(user, task: Task) -> bool:
    """
    The Focal Point (or the leader) edits the group's task while it is Draft or Needs completion. A task in
    the Master Plan is locked until the TMO sends it back; once its work has started (In progress or
    Completed) only Admin can change it (1.42).
    """
    if is_admin(user):
        return True
    # 1.50: a task the TMO added straight into the Master Plan stays the TMO's to edit until its work starts.
    if getattr(task, "added_by_tmo", False) and is_tmo(user) and not is_started(task):
        return True
    return task.status in EDITABLE and not is_started(task) and _member(user, task.work_group_id)


def can_delete_task(user, task: Task) -> bool:
    return can_edit_task(user, task)


def allowed_transitions(user, task: Task) -> list[str]:
    """
    Statuses the user may move this task to (excluding its current status):
      the group     Draft <-> Needs completion -> Ready to include; and back to Draft (withdraw) until the
                    leader decides. The leader's own decision goes through can_approve_task.
      the TMO       Leader Approved -> In Master Plan, or back to Needs completion (with a reason);
                    In Master Plan -> Needs completion (unlocks it and returns it to the group, with a
                    reason) while its work has not started. Only the TMO (and Admin) can do this.
      Admin         any status, started or not.
    A task whose work has started (In progress or Completed) stays as it is for everyone but Admin.
    """
    targets: set[str] = set()
    r = roles_of(user)
    if ADMIN in r:
        targets = set(ORDER)
    else:
        if TMO in r and task.status == APPROVED:
            targets |= {IN_PLAN, NEEDS}
        if TMO in r and task.status == IN_PLAN and not is_started(task):
            targets |= {NEEDS}
        if _member(user, task.work_group_id) and not is_started(task):
            if task.status in EDITABLE:
                targets |= {DRAFT, NEEDS, READY}
            elif task.status == READY:
                targets |= {DRAFT}
    targets.discard(task.status)
    return [s for s in ORDER if s in targets]


def can_approve_task(user, task: Task) -> bool:
    """The group's leader, their delegate (or an administrator) decides on the group's tasks Ready to include."""
    if task.status != READY:
        return False
    return is_admin(user) or (not is_started(task) and task.work_group_id in decide_group_ids(user))


def can_review_link(user, group_id: int | None) -> bool:
    """The leader of the group a link points to, their delegate (or an administrator) reviews it."""
    return group_id is not None and (is_admin(user) or group_id in decide_group_ids(user))


def can_view_governance(user) -> bool:
    return bool(decide_group_ids(user)) or sees_all(user)


def sync_team_roles() -> list[str]:
    """Make sure every work group has its three roles. Returns the names created."""
    from django.contrib.auth.models import Group

    from apps.masterdata.models import WorkGroup

    created = []
    for code in WorkGroup.objects.values_list("code", flat=True):
        for name in group_role_names(code):
            _, made = Group.objects.get_or_create(name=name)
            if made:
                created.append(name)
    return created
