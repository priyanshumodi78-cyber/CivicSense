"""Government Official Portal API endpoints (/api/v1/government/*)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.v1.deps import require_government_user
from app.database.session import get_db
from app.models.enums import IssueSeverity, IssueStatus
from app.models.user import User
from app.schemas.auth import UserResponse
from app.schemas.common import PaginatedResponse
from app.schemas.government import (
    AuthorityCreateRequest,
    AuthorityResponse,
    AuthorityUpdateRequest,
    CategoryDepartmentMappingCreateRequest,
    CategoryDepartmentMappingResponse,
    DepartmentCreateRequest,
    DepartmentResponse,
    DepartmentUpdateRequest,
    IssueAssignmentCreateRequest,
    IssueAssignmentResponse,
    IssueAssignmentUpdateRequest,
    IssueReassignRequest,
    JurisdictionCreateRequest,
    JurisdictionResponse,
    OfficialAccountCreateRequest,
    OfficialMembershipCreateRequest,
    OfficialMembershipResponse,
    OfficialMembershipUpdateRequest,
)
from app.schemas.issue import IssueResponse
from app.services import government_service, issue_service

router = APIRouter(prefix="/government", tags=["Government Portal"])


# ---------------------------------------------------------------------------
# Authorities
# ---------------------------------------------------------------------------


@router.get("/authorities", response_model=list[AuthorityResponse])
def list_authorities(
    include_inactive: bool = Query(default=False),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> list[AuthorityResponse]:
    authorities = government_service.list_authorities(
        db, current_user=current_user, include_inactive=include_inactive
    )
    return [AuthorityResponse.model_validate(a) for a in authorities]


@router.get("/authorities/{authority_id}", response_model=AuthorityResponse)
def get_authority(
    authority_id: UUID,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AuthorityResponse:
    authority = government_service.get_authority(
        db, authority_id=authority_id, current_user=current_user
    )
    return AuthorityResponse.model_validate(authority)


@router.post(
    "/authorities",
    response_model=AuthorityResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_authority(
    payload: AuthorityCreateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AuthorityResponse:
    authority = government_service.create_authority(
        db, payload=payload, current_user=current_user
    )
    return AuthorityResponse.model_validate(authority)


@router.patch("/authorities/{authority_id}", response_model=AuthorityResponse)
def update_authority(
    authority_id: UUID,
    payload: AuthorityUpdateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> AuthorityResponse:
    authority = government_service.update_authority(
        db, authority_id=authority_id, payload=payload, current_user=current_user
    )
    return AuthorityResponse.model_validate(authority)


# ---------------------------------------------------------------------------
# Jurisdictions (PostGIS MULTIPOLYGON)
# ---------------------------------------------------------------------------


@router.get(
    "/authorities/{authority_id}/jurisdictions",
    response_model=list[JurisdictionResponse],
)
def list_authority_jurisdictions(
    authority_id: UUID,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> list[JurisdictionResponse]:
    return government_service.list_authority_jurisdictions(
        db, authority_id=authority_id, current_user=current_user
    )


@router.post(
    "/jurisdictions",
    response_model=JurisdictionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_jurisdiction(
    payload: JurisdictionCreateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> JurisdictionResponse:
    return government_service.create_jurisdiction(
        db, payload=payload, current_user=current_user
    )


# ---------------------------------------------------------------------------
# Departments & Category-Department Mappings
# ---------------------------------------------------------------------------


@router.get("/departments", response_model=list[DepartmentResponse])
def list_departments(
    authority_id: UUID | None = Query(default=None),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> list[DepartmentResponse]:
    departments = government_service.list_departments(
        db, authority_id=authority_id, current_user=current_user
    )
    return [DepartmentResponse.model_validate(d) for d in departments]


@router.post(
    "/departments",
    response_model=DepartmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_department(
    payload: DepartmentCreateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> DepartmentResponse:
    dept = government_service.create_department(
        db, payload=payload, current_user=current_user
    )
    return DepartmentResponse.model_validate(dept)


@router.patch("/departments/{department_id}", response_model=DepartmentResponse)
def update_department(
    department_id: UUID,
    payload: DepartmentUpdateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> DepartmentResponse:
    dept = government_service.update_department(
        db, department_id=department_id, payload=payload, current_user=current_user
    )
    return DepartmentResponse.model_validate(dept)


@router.get(
    "/authorities/{authority_id}/mappings",
    response_model=list[CategoryDepartmentMappingResponse],
)
def list_category_mappings(
    authority_id: UUID,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> list[CategoryDepartmentMappingResponse]:
    mappings = government_service.list_category_department_mappings(
        db, authority_id=authority_id, current_user=current_user
    )
    return [CategoryDepartmentMappingResponse.model_validate(m) for m in mappings]


@router.post(
    "/mappings",
    response_model=CategoryDepartmentMappingResponse,
    status_code=status.HTTP_201_CREATED,
)
def upsert_category_mapping(
    payload: CategoryDepartmentMappingCreateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> CategoryDepartmentMappingResponse:
    mapping = government_service.upsert_category_department_mapping(
        db, payload=payload, current_user=current_user
    )
    return CategoryDepartmentMappingResponse.model_validate(mapping)


# ---------------------------------------------------------------------------
# Officials & Memberships
# ---------------------------------------------------------------------------


@router.post(
    "/officials/accounts",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin-only creation of a government portal account",
)
def create_official_account(
    payload: OfficialAccountCreateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    user = government_service.create_official_account(
        db, payload=payload, current_user=current_user
    )
    return UserResponse.model_validate(user)


@router.get("/officials", response_model=list[OfficialMembershipResponse])
def list_officials(
    authority_id: UUID | None = Query(default=None),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> list[OfficialMembershipResponse]:
    return government_service.list_official_memberships(
        db, authority_id=authority_id, current_user=current_user
    )


@router.post(
    "/officials",
    response_model=OfficialMembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_official_membership(
    payload: OfficialMembershipCreateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> OfficialMembershipResponse:
    return government_service.create_official_membership(
        db, payload=payload, current_user=current_user
    )


@router.patch("/officials/{membership_id}", response_model=OfficialMembershipResponse)
def update_official_membership(
    membership_id: UUID,
    payload: OfficialMembershipUpdateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> OfficialMembershipResponse:
    return government_service.update_official_membership(
        db,
        membership_id=membership_id,
        payload=payload,
        current_user=current_user,
    )


# ---------------------------------------------------------------------------
# Complaints & Assignments within Official Scope
# ---------------------------------------------------------------------------


@router.get(
    "/assignments",
    response_model=PaginatedResponse[IssueResponse],
    summary="List civic issues assigned to the logged-in official's authorized scope",
)
def list_scoped_complaints(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    category_id: int | None = Query(default=None, ge=1),
    severity: IssueSeverity | None = Query(default=None),
    issue_status: IssueStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[IssueResponse]:
    return issue_service.list_issues(
        db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        category_id=category_id,
        severity=severity,
        status=issue_status,
    )


@router.get(
    "/assignments/issue/{issue_id}/history",
    response_model=list[IssueAssignmentResponse],
    summary="Get assignment history for a complaint within official scope",
)
def get_issue_assignment_history(
    issue_id: UUID,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> list[IssueAssignmentResponse]:
    rows = government_service.list_issue_assignment_history(
        db, issue_id=issue_id, current_user=current_user
    )
    return [IssueAssignmentResponse.model_validate(row) for row in rows]


@router.post(
    "/assignments",
    response_model=IssueAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_complaint(
    payload: IssueAssignmentCreateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> IssueAssignmentResponse:
    assignment = government_service.assign_issue(
        db, payload=payload, current_user=current_user
    )
    return IssueAssignmentResponse.model_validate(assignment)


@router.patch("/assignments/{assignment_id}", response_model=IssueAssignmentResponse)
def update_complaint_assignment(
    assignment_id: UUID,
    payload: IssueAssignmentUpdateRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> IssueAssignmentResponse:
    assignment = government_service.update_assignment(
        db, assignment_id=assignment_id, payload=payload, current_user=current_user
    )
    return IssueAssignmentResponse.model_validate(assignment)


@router.post(
    "/assignments/{issue_id}/reassign",
    response_model=IssueAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def reassign_complaint(
    issue_id: UUID,
    payload: IssueReassignRequest,
    current_user: User = Depends(require_government_user),
    db: Session = Depends(get_db),
) -> IssueAssignmentResponse:
    assignment = government_service.reassign_issue(
        db, issue_id=issue_id, payload=payload, current_user=current_user
    )
    return IssueAssignmentResponse.model_validate(assignment)
