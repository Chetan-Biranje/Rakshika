"""Persistence models for tenants, identity, modules and workspace work items."""
from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, LargeBinary, JSON, String, Table, Column, Text, UniqueConstraint, false
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


user_roles = Table(
    "user_roles", Base.metadata,
    Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", String(36), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)
role_permissions = Table(
    "role_permissions", Base.metadata,
    Column("role_id", String(36), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", String(36), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    users: Mapped[list["User"]] = relationship(back_populates="tenant")
    modules: Mapped[list["TenantModule"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    tenant: Mapped[Tenant] = relationship(back_populates="users")
    roles: Mapped[list["Role"]] = relationship(secondary=user_roles, back_populates="users")


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_roles_tenant_name"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    users: Mapped[list[User]] = relationship(secondary=user_roles, back_populates="roles")
    permissions: Mapped[list["Permission"]] = relationship(secondary=role_permissions, back_populates="roles")


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    key: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    roles: Mapped[list[Role]] = relationship(secondary=role_permissions, back_populates="permissions")


class TenantModule(Base):
    __tablename__ = "tenant_modules"
    __table_args__ = (UniqueConstraint("tenant_id", "module_id", name="uq_tenant_modules_tenant_module"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    module_id: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    configuration: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    tenant: Mapped[Tenant] = relationship(back_populates="modules")


class WorkspaceProject(Base):
    __tablename__ = "workspace_projects"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_workspace_projects_tenant_id"),
        CheckConstraint("status IN ('active','on_hold','archived')", name="ck_workspace_projects_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class WorkspaceTask(Base):
    __tablename__ = "workspace_tasks"
    __table_args__ = (
        CheckConstraint("status IN ('open','in_progress','blocked','done','cancelled')", name="ck_workspace_tasks_status"),
        CheckConstraint("priority IN ('low','normal','high','critical')", name="ck_workspace_tasks_priority"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("workspace_projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class DocumentRecord(Base):
    __tablename__ = "document_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "storage_key", name="uq_documents_tenant_storage_key"),
        CheckConstraint("size_bytes >= 0", name="ck_documents_size_nonnegative"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected')", name="ck_approval_requests_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False, index=True)
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    requested_approver_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkflowDefinition(Base):
    __tablename__ = "workflow_definitions"
    __table_args__ = (
        CheckConstraint("status IN ('draft','active','archived')", name="ck_workflow_definitions_status"),
        CheckConstraint("version >= 1", name="ck_workflow_definitions_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    definition: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_workflow_runs_tenant_idempotency"),
        CheckConstraint("status IN ('queued','running','waiting_approval','succeeded','failed','cancelled')", name="ck_workflow_runs_status"),
        CheckConstraint("workflow_version >= 1", name="ck_workflow_runs_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflow_definitions.id", ondelete="CASCADE"), index=True)
    workflow_version: Mapped[int] = mapped_column(Integer, nullable=False)
    definition_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    input_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False, index=True)
    result_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_subscriptions_tenant"),
        CheckConstraint("plan_id IN ('open_source','premium','business','enterprise')", name="ck_subscriptions_plan"),
        CheckConstraint("status IN ('trial','active','cancelled','expired')", name="ck_subscriptions_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    trial_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(120), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


class RevokedAccessToken(Base):
    __tablename__ = "revoked_access_tokens"
    jti: Mapped[str] = mapped_column(String(36), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class DepartmentWorkItem(Base):
    __tablename__ = "department_work_items"
    __table_args__ = (
        Index("ix_dept_work_tenant_dept_status", "tenant_id", "department_id", "status"),
        CheckConstraint("status IN ('open','in_progress','in_review','completed','cancelled')",
                        name="ck_department_work_status"),
        CheckConstraint("version >= 1", name="ck_department_work_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    review_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class FabricationDailyReport(Base):
    __tablename__ = "fabrication_daily_reports"
    __table_args__ = (
        Index("ix_fab_report_tenant_site_status", "tenant_id", "site_code", "status"),
        UniqueConstraint("tenant_id", "site_code", "work_date", "shift", name="uq_fab_daily_shift"),
        CheckConstraint("manpower >= 0 AND manpower <= 10000", name="ck_fab_manpower"),
        CheckConstraint("shift IN ('day','night')", name="ck_fab_shift"),
        CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_fab_report_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    site_code: Mapped[str] = mapped_column(String(64), nullable=False)
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    shift: Mapped[str] = mapped_column(String(8), nullable=False)
    manpower: Mapped[int] = mapped_column(Integer, nullable=False)
    work_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    submitted_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmployeeRecord(Base):
    __tablename__ = "employee_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "employee_code", name="uq_employee_code"),
        CheckConstraint("status IN ('active','inactive')", name="ck_employee_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    employee_code: Mapped[str] = mapped_column(String(48), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    job_title: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class SalesLead(Base):
    __tablename__ = "sales_leads"
    __table_args__ = (
        CheckConstraint("stage IN ('new','qualified','won','lost')", name="ck_sales_lead_stage"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    opportunity: Mapped[str] = mapped_column(String(160), nullable=False)
    stage: Mapped[str] = mapped_column(String(16), default="new", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ExpenseRecord(Base):
    __tablename__ = "expense_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "reference", name="uq_expense_reference"),
        CheckConstraint("amount_minor > 0", name="ck_expense_amount"),
        CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_expense_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    description: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("tenant_id", "sku", name="uq_inventory_sku"),
        CheckConstraint("quantity >= 0 AND quantity <= 1000000000", name="ck_inventory_quantity"),
        CheckConstraint("version >= 1", name="ck_inventory_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    sku: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class LeaveRequest(Base):
    __tablename__ = "hr_leave_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "employee_id", "start_date", "end_date", name="uq_leave_period"),
        CheckConstraint("end_date >= start_date", name="ck_leave_dates"),
        CheckConstraint("category IN ('annual','sick','unpaid','other')", name="ck_leave_category"),
        CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_leave_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employee_records.id"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class AttendanceRecord(Base):
    __tablename__ = "hr_attendance_records"
    __table_args__ = (
        Index("ix_attendance_tenant_status", "tenant_id", "status"),
        UniqueConstraint("tenant_id", "employee_id", "work_date", name="uq_employee_attendance_day"),
        CheckConstraint("minutes_worked >= 0 AND minutes_worked <= 1440", name="ck_attendance_minutes"),
        CheckConstraint("version >= 1", name="ck_attendance_version"),
        CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_attendance_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employee_records.id"), nullable=False)
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    site_code: Mapped[str] = mapped_column(String(48), nullable=False)
    minutes_worked: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class PayrollDraft(Base):
    __tablename__ = "payroll_drafts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "employee_id", "period_start", name="uq_payroll_employee_period"),
        CheckConstraint("gross_minor >= 0 AND deductions_minor >= 0 AND deductions_minor <= gross_minor", name="ck_payroll_amounts"),
        CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_payroll_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employee_records.id"), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    gross_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    deductions_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class PurchaseRequest(Base):
    __tablename__ = "purchase_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "reference", name="uq_purchase_reference"),
        CheckConstraint("quantity > 0 AND quantity <= 1000000", name="ck_purchase_quantity"),
        CheckConstraint("unit_cost_minor >= 0", name="ck_purchase_cost"),
        CheckConstraint("status IN ('submitted','approved','rejected','received')", name="ck_purchase_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    inventory_id: Mapped[str] = mapped_column(ForeignKey("inventory_items.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    supplier_name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    received_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_ledger_code"),
        CheckConstraint("kind IN ('asset','liability','equity','income','expense')", name="ck_ledger_kind"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)


class JournalEntry(Base):
    __tablename__ = "journal_entries"
    __table_args__ = (
        UniqueConstraint("tenant_id", "reference", name="uq_journal_ref"),
        CheckConstraint("total_minor > 0", name="ck_journal_total"),
        CheckConstraint("status IN ('draft','posted')", name="ck_journal_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    memo: Mapped[str] = mapped_column(String(240), nullable=False)
    lines: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    total_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    posted_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class InvoiceDraft(Base):
    __tablename__ = "invoice_drafts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "reference", name="uq_invoice_draft_ref"),
        CheckConstraint("subtotal_minor > 0 AND tax_minor >= 0 AND total_minor = subtotal_minor + tax_minor", name="ck_invoice_draft_total"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False)
    lines: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    subtotal_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tax_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)


class SalesOrder(Base):
    __tablename__ = "sales_orders"
    __table_args__ = (
        UniqueConstraint("tenant_id", "reference", name="uq_sales_order_reference"),
        CheckConstraint("status IN ('submitted','approved','rejected','dispatched')", name="ck_sales_order_status"),
        CheckConstraint("total_minor > 0", name="ck_sales_order_total"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    lines: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    total_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    dispatched_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AttendanceAssignment(Base):
    """Explicit supervisor permission for one employee at one site."""
    __tablename__ = "attendance_assignments"
    __table_args__ = (
        UniqueConstraint("tenant_id", "supervisor_id", "employee_id", "site_code",
                         name="uq_attendance_assignment"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    supervisor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employee_records.id"), nullable=False)
    site_code: Mapped[str] = mapped_column(String(48), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AttendanceSyncReceipt(Base):
    """A retry can return the same receipt without creating another attendance row."""
    __tablename__ = "attendance_sync_receipts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "actor_id", "event_id", name="uq_attendance_sync_event"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False)
    payload_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    attendance_id: Mapped[str] = mapped_column(ForeignKey("hr_attendance_records.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AttendanceEvidence(Base):
    """Optional encrypted evidence, separate from the attendance record."""
    __tablename__ = "attendance_evidence"
    __table_args__ = (
        UniqueConstraint("tenant_id", "attendance_id", name="uq_attendance_evidence_record"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    attendance_id: Mapped[str] = mapped_column(ForeignKey("hr_attendance_records.id"), nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    nonce: Mapped[bytes] = mapped_column(LargeBinary(12), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class WarehouseLocation(Base):
    __tablename__ = "warehouse_locations"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_warehouse_code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class InventoryPlacement(Base):
    """Storage label only; the inventory item remains the single stock balance."""
    __tablename__ = "inventory_placements"
    __table_args__ = (
        UniqueConstraint("tenant_id", "inventory_id", name="uq_inventory_placement"),
        CheckConstraint("version >= 1", name="ck_placement_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    inventory_id: Mapped[str] = mapped_column(ForeignKey("inventory_items.id"), nullable=False)
    location_id: Mapped[str] = mapped_column(ForeignKey("warehouse_locations.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class WarehouseBalance(Base):
    """Allocated portion of the existing tenant-wide inventory quantity."""
    __tablename__ = "warehouse_balances"
    __table_args__ = (
        UniqueConstraint("tenant_id", "inventory_id", "location_id", name="uq_warehouse_balance"),
        CheckConstraint("quantity >= 0 AND quantity <= 1000000000", name="ck_warehouse_balance_qty"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    inventory_id: Mapped[str] = mapped_column(ForeignKey("inventory_items.id"), nullable=False)
    location_id: Mapped[str] = mapped_column(ForeignKey("warehouse_locations.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class WarehouseMovement(Base):
    """Immutable allocation, release or transfer record; no change to total stock."""
    __tablename__ = "warehouse_movements"
    __table_args__ = (
        UniqueConstraint("tenant_id", "reference", name="uq_warehouse_movement_ref"),
        CheckConstraint("quantity > 0 AND quantity <= 1000000000", name="ck_warehouse_movement_qty"),
        CheckConstraint("source_location_id IS NOT NULL OR destination_location_id IS NOT NULL",
                        name="ck_warehouse_movement_location"),
        CheckConstraint("source_location_id IS NULL OR destination_location_id IS NULL OR source_location_id <> destination_location_id",
                        name="ck_warehouse_movement_distinct"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    inventory_id: Mapped[str] = mapped_column(ForeignKey("inventory_items.id"), nullable=False)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    source_location_id: Mapped[str | None] = mapped_column(ForeignKey("warehouse_locations.id"), nullable=True)
    destination_location_id: Mapped[str | None] = mapped_column(ForeignKey("warehouse_locations.id"), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class InventoryIdentifier(Base):
    __tablename__ = "inventory_identifiers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "value", name="uq_inventory_identifier"),
        CheckConstraint("kind IN ('barcode','qr')", name="ck_identifier_kind"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    inventory_id: Mapped[str] = mapped_column(ForeignKey("inventory_items.id"), nullable=False)
    value: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class StockReservation(Base):
    __tablename__ = "stock_reservations"
    __table_args__ = (
        Index("ix_reservation_tenant_inventory_status", "tenant_id", "inventory_id", "status"),
        UniqueConstraint("tenant_id", "order_id", "inventory_id", name="uq_order_reservation_line"),
        CheckConstraint("quantity > 0 AND quantity <= 1000000", name="ck_reservation_qty"),
        CheckConstraint("status IN ('held','released','consumed')", name="ck_reservation_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("sales_orders.id"), nullable=False)
    inventory_id: Mapped[str] = mapped_column(ForeignKey("inventory_items.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="held", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class FabricationWorkOrder(Base):
    """A bounded piece-count work order; material and quality records are separate."""
    __tablename__ = "fabrication_work_orders"
    __table_args__ = (
        Index("ix_fab_order_tenant_site_status", "tenant_id", "site_code", "status"),
        Index("ix_fab_order_tenant_site_created", "tenant_id", "site_code", "created_at", "id"),
        UniqueConstraint("tenant_id", "reference", name="uq_fabrication_order_reference"),
        CheckConstraint("target_quantity BETWEEN 1 AND 1000000", name="ck_fab_order_target"),
        CheckConstraint("completed_quantity BETWEEN 0 AND target_quantity", name="ck_fab_order_progress"),
        CheckConstraint("version >= 1", name="ck_fab_order_version"),
        CheckConstraint(
            "status IN ('submitted','approved','rejected','in_progress','completed')",
            name="ck_fab_order_status",
        ),
        CheckConstraint(
            "(status = 'completed' AND completed_quantity = target_quantity) OR "
            "(status != 'completed' AND completed_quantity < target_quantity)",
            name="ck_fab_order_completion",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    site_code: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    planned_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    decided_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class FabricationJobCard(Base):
    """One piece-count allocation within a fabrication work order."""
    __tablename__ = "fabrication_job_cards"
    __table_args__ = (
        Index("ix_fab_card_tenant_order_status", "tenant_id", "order_id", "status"),
        UniqueConstraint("tenant_id", "reference", name="uq_fab_card_reference"),
        CheckConstraint("target_quantity BETWEEN 1 AND 1000000", name="ck_fab_card_target"),
        CheckConstraint("completed_quantity BETWEEN 0 AND target_quantity", name="ck_fab_card_progress"),
        CheckConstraint("version >= 1", name="ck_fab_card_version"),
        CheckConstraint("status IN ('planned','in_progress','completed')", name="ck_fab_card_status"),
        CheckConstraint(
            "(status = 'completed' AND completed_quantity = target_quantity) OR "
            "(status != 'completed' AND completed_quantity < target_quantity)",
            name="ck_fab_card_completion",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[str] = mapped_column(String(36), ForeignKey("fabrication_work_orders.id"), index=True)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    operation: Mapped[str] = mapped_column(String(160), nullable=False)
    team_code: Mapped[str] = mapped_column(String(48), nullable=False)
    target_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="planned", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class FabricationMaterialMovement(Base):
    """Append-only issue/return ledger for unallocated inventory."""
    __tablename__ = "fabrication_material_movements"
    __table_args__ = (
        Index("ix_fab_movement_tenant_order_kind", "tenant_id", "order_id", "kind"),
        UniqueConstraint("tenant_id", "reference", name="uq_fab_material_reference"),
        CheckConstraint("quantity BETWEEN 1 AND 1000000", name="ck_fab_material_qty"),
        CheckConstraint("stock_version >= 1", name="ck_fab_material_version"),
        CheckConstraint(
            "(kind = 'issue' AND issue_id IS NULL) OR "
            "(kind = 'return' AND issue_id IS NOT NULL)",
            name="ck_fab_material_kind",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[str] = mapped_column(String(36), ForeignKey("fabrication_work_orders.id"), index=True)
    inventory_id: Mapped[str] = mapped_column(String(36), ForeignKey("inventory_items.id"), nullable=False)
    issue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("fabrication_material_movements.id"), index=True)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class FabricationQualityInspection(Base):
    """Full-order quantity inspection, with independently reviewed results."""
    __tablename__ = "fabrication_quality_inspections"
    __table_args__ = (
        UniqueConstraint("tenant_id", "reference", name="uq_fab_inspection_reference"),
        UniqueConstraint("tenant_id", "order_id", "attempt", name="uq_fab_inspection_attempt"),
        CheckConstraint("attempt >= 1", name="ck_fab_inspection_attempt"),
        CheckConstraint("checked_quantity BETWEEN 1 AND 1000000", name="ck_fab_inspection_quantity"),
        CheckConstraint("defect_quantity BETWEEN 0 AND checked_quantity", name="ck_fab_inspection_defects"),
        CheckConstraint("status IN ('submitted','accepted','rejected')", name="ck_fab_inspection_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[str] = mapped_column(String(36), ForeignKey("fabrication_work_orders.id"), index=True)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    checked_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    defect_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    findings: Mapped[str] = mapped_column(Text, nullable=False)
    corrective_action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    decided_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"))
    decision_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class ShiftRoster(Base):
    __tablename__ = "hr_shift_rosters"
    __table_args__ = (
        UniqueConstraint("tenant_id", "employee_id", "work_date", name="uq_roster_employee_day"),
        CheckConstraint("shift IN ('day','night')", name="ck_roster_shift"),
        CheckConstraint("planned_minutes BETWEEN 1 AND 1440", name="ck_roster_minutes"),
        CheckConstraint("version >= 1", name="ck_roster_version"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employee_records.id"), nullable=False)
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    site_code: Mapped[str] = mapped_column(String(48), nullable=False)
    shift: Mapped[str] = mapped_column(String(16), nullable=False)
    planned_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AttendanceCorrection(Base):
    __tablename__ = "hr_attendance_corrections"
    __table_args__ = (
        UniqueConstraint("tenant_id", "reference", name="uq_attendance_correction_ref"),
        CheckConstraint("old_minutes BETWEEN 0 AND 1440 AND new_minutes BETWEEN 0 AND 1440 AND old_minutes != new_minutes", name="ck_correction_minutes"),
        CheckConstraint("attendance_version >= 1", name="ck_correction_version"),
        CheckConstraint("status IN ('submitted','approved','rejected')", name="ck_correction_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    attendance_id: Mapped[str] = mapped_column(ForeignKey("hr_attendance_records.id"), index=True)
    reference: Mapped[str] = mapped_column(String(48), nullable=False)
    old_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    new_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    attendance_version: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="submitted", nullable=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decision_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IntegrationEvent(Base):
    """Minimal transaction-bound notification event; no business payload."""
    __tablename__ = "integration_events"
    __table_args__ = (
        CheckConstraint("status IN ('pending','leased','acknowledged','blocked')", name="ck_integration_event_status"),
        CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_integration_event_attempts"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lease_id: Mapped[str | None] = mapped_column(String(36))
    leased_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FabricationSiteGrant(Base):
    """An explicit site boundary for an existing department-authorized user."""
    __tablename__ = "fabrication_site_grants"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "site_code", name="uq_fabrication_site_grant"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    site_code: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RefreshCredential(Base):
    __tablename__ = "refresh_credentials"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("auth_sessions.id", ondelete="CASCADE"), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class WorkSite(Base):
    __tablename__ = "work_sites"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_work_site_code"),
        CheckConstraint("latitude_e6 BETWEEN -90000000 AND 90000000", name="ck_site_latitude"),
        CheckConstraint("longitude_e6 BETWEEN -180000000 AND 180000000", name="ck_site_longitude"),
        CheckConstraint("radius_m BETWEEN 25 AND 1000", name="ck_site_radius"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    latitude_e6: Mapped[int] = mapped_column(Integer, nullable=False)
    longitude_e6: Mapped[int] = mapped_column(Integer, nullable=False)
    radius_m: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SiteMembership(Base):
    __tablename__ = "site_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "site_id", "user_id", name="uq_site_user"),
        CheckConstraint("role IN ('worker','supervisor')", name="ck_site_role"),
        CheckConstraint("(role = 'worker' AND employee_id IS NOT NULL) OR (role = 'supervisor' AND employee_id IS NULL)", name="ck_site_employee"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    site_id: Mapped[str] = mapped_column(ForeignKey("work_sites.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employee_records.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AttendanceSyncEvent(Base):
    __tablename__ = "attendance_sync_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "event_id", name="uq_site_attendance_sync_event"),
        UniqueConstraint("attendance_id", name="uq_attendance_sync_record"),
        CheckConstraint("location_result IN ('not_provided','within_radius','outside_radius','uncertain')", name="ck_attendance_location_result"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    site_id: Mapped[str] = mapped_column(ForeignKey("work_sites.id"), nullable=False)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False)
    attendance_id: Mapped[str] = mapped_column(ForeignKey("hr_attendance_records.id"), nullable=False)
    location_result: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class UserMfa(Base):
    """Encrypted TOTP configuration and hashed one-time recovery codes."""
    __tablename__ = "user_mfa"
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    secret_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recovery_hashes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApiKey(Base):
    """Hashed, scope-bounded service/integration API credential."""
    __tablename__ = "api_keys"
    __table_args__ = (
        UniqueConstraint("key_hash", name="uq_api_keys_hash"),
        UniqueConstraint("tenant_id", "name", name="uq_api_keys_tenant_name"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class DocumentObject(Base):
    """Integrity metadata linking DocumentRecord to stored binary bytes."""
    __tablename__ = "document_objects"
    document_id: Mapped[str] = mapped_column(String(36), ForeignKey("document_records.id", ondelete="CASCADE"), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(32), default="local", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class WebhookEndpoint(Base):
    """Tenant-configured outbound webhook destination with encrypted HMAC signing key."""
    __tablename__ = "webhook_endpoints"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_webhook_tenant_name"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    events: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    secret_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class WorkflowRunApproval(Base):
    """Links a paused automation workflow run node to a human ApprovalRequest."""
    __tablename__ = "workflow_run_approvals"
    __table_args__ = (
        UniqueConstraint("approval_id", name="uq_workflow_run_approval_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("workflow_runs.id", ondelete="CASCADE"), index=True)
    node_id: Mapped[str] = mapped_column(String(80), nullable=False)
    approval_id: Mapped[str] = mapped_column(String(36), ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AiProviderConfig(Base):
    """Tenant-scoped local AI adapter configuration; external actions disabled by default."""
    __tablename__ = "ai_provider_configs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_ai_provider_tenant_name"),
        CheckConstraint(
            "provider_kind IN ('disabled','local_ollama','aelyrix_local','openai_compatible_local')",
            name="ck_ai_provider_kind",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_kind: Mapped[str] = mapped_column(String(32), default="disabled", nullable=False)
    base_url: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    allow_external_actions: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    require_human_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AiAgentRun(Base):
    """Audited AI task execution record with optional human-approval gating."""
    __tablename__ = "ai_agent_runs"
    __table_args__ = (
        CheckConstraint(
            "task_type IN ('summarize','draft_work_item','classify','qa_review')",
            name="ck_ai_agent_task_type",
        ),
        CheckConstraint(
            "status IN ('pending_approval','queued','completed','failed','rejected')",
            name="ck_ai_agent_run_status",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey("ai_provider_configs.id", ondelete="CASCADE"), index=True)
    requested_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    task_type: Mapped[str] = mapped_column(String(40), nullable=False)
    prompt_summary: Mapped[str] = mapped_column(String(2000), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    approval_request_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("approval_requests.id"), nullable=True)
    output_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# Rakshika Dedicated Research Platform Models
# ---------------------------------------------------------------------------

class ResearchProject(Base):
    """Tenant-isolated research project with objectives, questions, hypotheses and milestones."""
    __tablename__ = "research_projects"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planning','active','review','completed','archived')",
            name="ck_research_project_status",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="planning", nullable=False)
    domain: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    objectives: Mapped[str] = mapped_column(Text, default="", nullable=False)
    research_questions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    hypotheses: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    methodology_plan: Mapped[str] = mapped_column(Text, default="", nullable=False)
    milestones: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    decisions: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ResearchSource(Base):
    """Literature reference and paper metadata with provenance tracking."""
    __tablename__ = "research_sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('paper','preprint','book','dataset','standard','web','report')",
            name="ck_research_source_type",
        ),
        CheckConstraint(
            "status IN ('to_read','reading','reviewed','cited','excluded')",
            name="ck_research_source_status",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("research_projects.id", ondelete="SET NULL"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    authors: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    venue: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    doi: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    url: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    topic: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), default="paper", nullable=False)
    provenance: Mapped[str] = mapped_column(String(240), default="user_entered", nullable=False)
    abstract_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="to_read", nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ResearchNote(Base):
    """Structured research note or evidence item with epistemic classification."""
    __tablename__ = "research_notes"
    __table_args__ = (
        CheckConstraint(
            "evidence_status IN ('verified_fact','source_derived','hypothesis','suggestion','unknown')",
            name="ck_research_note_evidence",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("research_projects.id", ondelete="SET NULL"), index=True, nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("research_sources.id", ondelete="SET NULL"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="observation", nullable=False)
    evidence_status: Mapped[str] = mapped_column(String(24), default="unknown", nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ResearchExperiment(Base):
    """Experiment record with methodology, authorized environment flag, and reproducibility digest."""
    __tablename__ = "research_experiments"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('planned','running','pass','fail','inconclusive')",
            name="ck_research_experiment_outcome",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("research_projects.id", ondelete="SET NULL"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    methodology: Mapped[str] = mapped_column(Text, default="", nullable=False)
    environment: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    authorized_env: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    inputs_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    outputs_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), default="planned", nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reproducibility_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ResearchDataset(Base):
    """Registered research dataset metadata with classification and integrity checksum."""
    __tablename__ = "research_datasets"
    __table_args__ = (
        CheckConstraint(
            "classification IN ('public','internal','confidential')",
            name="ck_research_dataset_class",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("research_projects.id", ondelete="SET NULL"), index=True, nullable=True)
    experiment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("research_experiments.id", ondelete="SET NULL"), index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(240), nullable=False)
    version: Mapped[str] = mapped_column(String(48), default="1.0.0", nullable=False)
    classification: Mapped[str] = mapped_column(String(24), default="internal", nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    schema_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ResearchPaper(Base):
    """Structured IMRaD research paper manuscript with Markdown/LaTeX/Overleaf export."""
    __tablename__ = "research_papers"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','review','ready')",
            name="ck_research_paper_status",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("research_projects.id", ondelete="SET NULL"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    authors: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    abstract: Mapped[str] = mapped_column(Text, default="", nullable=False)
    introduction: Mapped[str] = mapped_column(Text, default="", nullable=False)
    related_work: Mapped[str] = mapped_column(Text, default="", nullable=False)
    methodology: Mapped[str] = mapped_column(Text, default="", nullable=False)
    results: Mapped[str] = mapped_column(Text, default="", nullable=False)
    discussion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    conclusion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ResearchPaperComment(Base):
    """Inline comment / review thread attached to a research paper section."""
    __tablename__ = "research_paper_comments"
    __table_args__ = (
        CheckConstraint("status IN ('open','resolved')", name="ck_paper_comment_status"),
        CheckConstraint(
            "section IN ('general','abstract','introduction','related_work','methodology','results','discussion','limitations','conclusion')",
            name="ck_paper_comment_section",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("research_papers.id", ondelete="CASCADE"), index=True)
    parent_comment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("research_paper_comments.id", ondelete="CASCADE"), nullable=True)
    section: Mapped[str] = mapped_column(String(32), default="general", nullable=False)
    anchor_text: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    author_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    resolved_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
