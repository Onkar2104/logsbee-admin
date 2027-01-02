# Browser and owner contracts

Public routes start at `/api/admin/v1`. For the User rows below, append the **same** resource suffix to `/internal/admin/v1`. Both methods and suffixes are fixed. The cookie policy, environment and header requirements in the README apply to every row. All routes bind to this instance's environment. User scope is mandatory for decision and reconciliation operations. Authorization is evaluated on every request.

**Challenge** routes use the owner-controlled pre-login or challenge exchange. **Refresh** permits only the refresh/logout ceremony. **Active** requires a live administrator. A named permission adds the BFF live `/me` check. Keyed changes require confirmation, revision where applicable, purpose-bound reauthentication and independent owner review. A second approval cannot be supplied through a body flag. A reviewer must retain authority through execution. The OTP and proof lifetime constraints are unchanged.

Each User mapping below is contract-tested against the installed router. HTTP execution is sampled by risk and family. The mapping itself establishes no production invitation transport, external integrity, service enablement or successful execution of an arbitrary business intent. See the milestone report for the executed journeys.

|Method|Browser and User suffix|User policy|Body and filters|Status, code, data DTO|Decision and idempotency|
|---|---|---|---|---|---|
|GET|`/accounts`|admin.accounts.read|Query AccountsQuery|200 ACCOUNTS_RETRIEVED -> Page_Account_|Session policy|
|GET|`/accounts/invitations`|admin.accounts.invite|Query AccountsInvitationsQuery|200 INVITATIONS_RETRIEVED -> Page_Invitation_|Session policy|
|POST|`/accounts/invitations`|admin.accounts.invite|AccountInvite|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/accounts/invitations/{id}/reissue`|admin.accounts.invite|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/accounts/invitations/{id}/revoke`|admin.accounts.revoke|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/accounts/{id}`|admin.accounts.read|None|200 ACCOUNT_RETRIEVED -> Account|Session policy|
|PATCH|`/accounts/{id}`|admin.accounts.update|AccountPatch|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/accounts/{id}/activate`|admin.accounts.activate|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/accounts/{id}/delete`|admin.accounts.delete|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/accounts/{id}/restore`|admin.accounts.restore|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/accounts/{id}/revoke-sessions`|admin.accounts.revoke|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/accounts/{id}/suspend`|admin.accounts.suspend|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/approvals`|admin.approvals.read (User)|Query ApprovalsQuery|200 APPROVALS_RETRIEVED -> Page_Approval_|Session policy|
|GET|`/approvals/{id}`|admin.approvals.read (User)|None|200 APPROVAL_RETRIEVED -> ApprovalDetail|Session policy|
|POST|`/approvals/{id}/approve`|admin.approvals.decide (User)|Decision|200 ADMIN_ROLES_ASSIGNED -> Execution<br>201 ADMIN_ROLE_CREATED -> Execution<br>200 ADMIN_ROLE_DELETED -> Execution<br>200 ADMIN_ROLE_UPDATED -> Execution<br>202 APPROVAL_ACCEPTED -> Approval<br>202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus<br>200 OWNER_CHANGE_APPLIED -> Execution|Key + step-up + independent decision|
|POST|`/approvals/{id}/confirm-execution`|admin.approvals.read (User)|Decision|200 ADMIN_ROLES_ASSIGNED -> Execution<br>201 ADMIN_ROLE_CREATED -> Execution<br>200 ADMIN_ROLE_DELETED -> Execution<br>200 ADMIN_ROLE_UPDATED -> Execution<br>202 APPROVAL_ACCEPTED -> Approval<br>202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus<br>200 OWNER_CHANGE_APPLIED -> Execution|Key + step-up + independent decision|
|POST|`/approvals/{id}/reject`|admin.approvals.decide (User)|Decision|200 APPROVAL_REJECTED -> Approval<br>202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/audit-events`|admin.audit.read|Query AuditEventsQuery|200 ADMIN_AUDIT_RETRIEVED -> Page_Event_|Session policy|
|GET|`/audit-events/{id}`|admin.audit.read|None|200 ADMIN_AUDIT_EVENT_RETRIEVED -> Event|Session policy|
|GET|`/auth/csrf`|challenge|None|200 CSRF_TOKEN_ISSUED -> Csrf|Session policy|
|POST|`/auth/login`|challenge|Login|200 ADMIN_OTP_REQUIRED -> ChallengeResponse|Session policy|
|POST|`/auth/logout`|refresh|Empty|200 ADMIN_LOGOUT_SUCCESS -> Done|Session policy|
|POST|`/auth/mfa/confirm`|challenge|Confirm|200 ADMIN_MFA_ENROLLED -> RecoverySet|Session policy|
|POST|`/auth/mfa/enroll`|challenge|ChallengeRef|200 ADMIN_MFA_ENROLLMENT_REQUIRED -> Enrollment|Session policy|
|POST|`/auth/mfa/recover`|challenge|Recover|200 ADMIN_MFA_RECOVERY_STARTED -> ChallengeResponse|Session policy|
|POST|`/auth/mfa/recovery-codes/regenerate`|active|Decision|200 ADMIN_RECOVERY_CODES_REGENERATED -> RecoverySet|Fresh proof, one-time display|
|POST|`/auth/mfa/start`|challenge|Login|200 ADMIN_OTP_REQUIRED -> ChallengeResponse|Session policy|
|POST|`/auth/refresh`|refresh|Empty|200 ADMIN_SESSION_REFRESHED -> SessionResult|Session policy|
|POST|`/auth/resend`|challenge|ChallengeRef|200 ADMIN_OTP_REQUIRED -> ChallengeResponse|Session policy|
|POST|`/auth/step-up`|active|StepStart|200 ADMIN_OTP_REQUIRED -> ChallengeResponse|Action proof ceremony|
|POST|`/auth/step-up/verify`|active|Verify|200 ADMIN_REAUTHENTICATED -> Proof<br>200 ADMIN_TOTP_REQUIRED -> ChallengeResponse|Action proof ceremony|
|POST|`/auth/team/invitations/accept`|challenge|AcceptTeam|200 INVITATION_ACCEPTED -> Accepted|Session policy|
|POST|`/auth/verify`|challenge|Verify|200 ADMIN_LOGIN_SUCCESS -> Identity<br>200 ADMIN_MFA_ENROLLMENT_REQUIRED -> ChallengeResponse<br>200 ADMIN_TOTP_REQUIRED -> ChallengeResponse|Session policy|
|GET|`/capabilities`|active|None|200 OWNER_CAPABILITIES_RETRIEVED -> Capabilities|Session policy|
|GET|`/environments`|active|None|200 ENVIRONMENTS_RETRIEVED ? list[Environment]|Session policy|
|POST|`/environments/switch`|active|Switch|200 ADMIN_ENVIRONMENT_SWITCHED -> Identity|Session policy|
|GET|`/me`|active|None|200 ADMIN_PROFILE_RETRIEVED -> Identity|Session policy|
|GET|`/operations/{id}`|admin.approvals.read (User)|None|200 OPERATION_RETRIEVED -> OperationStatus|Session policy|
|GET|`/organizations`|admin.organizations.read|Query OrganizationsQuery|200 ORGANIZATIONS_RETRIEVED -> Page_Organization_|Session policy|
|GET|`/organizations/{id}`|admin.organizations.read|None|200 ORGANIZATION_RETRIEVED -> Organization|Session policy|
|GET|`/permissions`|admin.roles.read|Query PermissionsQuery|200 ADMIN_PERMISSIONS_RETRIEVED -> Page_Permission_|Session policy|
|GET|`/readiness`|admin.services.health.read|None|200 OWNER_READY -> Readiness|Session policy|
|GET|`/roles`|admin.roles.read|Query PermissionsQuery|200 ADMIN_ROLES_RETRIEVED -> Page_Role_|Session policy|
|POST|`/roles`|admin.roles.manage|RoleCreate|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/roles/{id}`|admin.roles.read|None|200 ADMIN_ROLE_RETRIEVED -> Role|Session policy|
|PATCH|`/roles/{id}`|admin.roles.manage|RolePatch|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/roles/{id}/delete`|admin.roles.manage|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/services`|admin.registry.read|Query ServicesQuery|200 SERVICES_RETRIEVED -> Page_ServiceEntry_|Session policy|
|POST|`/services`|admin.registry.manage|ServiceCreate|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/services/discovery-candidates`|admin.registry.manage|Query PermissionsQuery|200 DISCOVERY_CANDIDATES_RETRIEVED -> Page_ServiceEntry_|Session policy|
|POST|`/services/discovery-candidates`|admin.registry.manage|ServiceCreate|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/services/discovery-candidates/{id}`|admin.registry.manage|None|200 SERVICE_RETRIEVED -> ServiceEntry|Session policy|
|POST|`/services/discovery-candidates/{id}/approve`|admin.registry.manage|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/services/discovery-candidates/{id}/reject`|admin.registry.manage|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/services/{id}`|admin.registry.read|None|200 SERVICE_RETRIEVED -> ServiceEntry|Session policy|
|PATCH|`/services/{id}`|admin.registry.manage|ServiceUpdate|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/services/{id}/audit-events`|admin.audit.read|Query AccountsInvitationsQuery|200 ADMIN_AUDIT_RETRIEVED -> Page_Event_|Session policy|
|POST|`/services/{id}/disable`|admin.registry.manage|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/services/{id}/enable`|admin.registry.manage|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/team`|admin.team.read|Query TeamQuery|200 ADMIN_TEAM_RETRIEVED -> Page_TeamMember_|Session policy|
|GET|`/team/invitations`|admin.team.invite|Query AccountsInvitationsQuery|200 INVITATIONS_RETRIEVED -> Page_Invitation_|Session policy|
|POST|`/team/invitations`|admin.team.invite|TeamInvite|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/team/invitations/{id}/reissue`|admin.team.invite|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/team/invitations/{id}/revoke`|admin.team.revoke|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/team/sessions/{id}/revoke`|admin.team.revoke|SessionDecision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/team/{id}`|admin.team.read|None|200 ADMIN_PROFILE_RETRIEVED -> TeamDetail|Session policy|
|PATCH|`/team/{id}`|admin.team.update|Rename|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/team/{id}/activate`|admin.team.activate|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/team/{id}/delete`|admin.team.delete|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/team/{id}/restore`|admin.team.restore|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|POST|`/team/{id}/revoke-sessions`|admin.team.revoke|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|PUT|`/team/{id}/role-assignments`|admin.roles.assign|Assign|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|
|GET|`/team/{id}/sessions`|admin.team.read|Query AccountsInvitationsQuery|200 ADMIN_SESSIONS_RETRIEVED -> Page_AdminSession_|Session policy|
|POST|`/team/{id}/suspend`|admin.team.suspend|Decision|202 APPROVAL_REQUIRED -> Approval<br>200 OPERATION_RETRIEVED -> OperationStatus|Key + step-up + independent decision|

|GET|`/dashboard`|active + per-component privileges|None|200 DASHBOARD_RETRIEVED -> Dashboard|User identity plus at most six authorized calls|
|GET|`/health/live`|probe|None|200 ADMIN_AVAILABLE -> Done|Local process only|
|GET|`/health/ready`|probe|None|200 ADMIN_AVAILABLE -> Done|Credential-free User CSRF probe over mTLS, 503 if unavailable|

Workload-only `POST /delegations` is a typed private health grant request. User's `/authorizations/check` belongs to the receiving service. The adapter excludes direct browser issuance, authority consumption and product customer invitation acceptance. Audit writes belong to User. No Admin-owned business mutation requires a separate audit ingestion operation.

## Application codes

These messages are compared byte-for-byte at the adapter boundary. A wrong endpoint, code, schema, status or message fails with a controlled 502. Status applies to the code in its documented operation. The 202 states are approval records. Use `/operations/{id}` to distinguish them from execution.

|Status|Application code|Canonical message|
|---|---|---|
|200|`ACCOUNTS_RETRIEVED`|Accounts retrieved successfully.|
|200|`ACCOUNT_RETRIEVED`|Account retrieved successfully.|
|200|`ADMIN_AUDIT_EVENT_RETRIEVED`|Audit event retrieved successfully.|
|200|`ADMIN_AUDIT_RETRIEVED`|Audit events retrieved successfully.|
|200|`ADMIN_ENVIRONMENT_SWITCHED`|Environment switched successfully.|
|200|`ADMIN_LOGIN_SUCCESS`|Signed in successfully.|
|200|`ADMIN_LOGOUT_SUCCESS`|Signed out successfully.|
|200|`ADMIN_MFA_ENROLLED`|Authenticator enrolled. Save your recovery codes securely.|
|200|`ADMIN_MFA_ENROLLMENT_REQUIRED`|Set up your authenticator to continue.|
|200|`ADMIN_MFA_RECOVERY_STARTED`|Set up a replacement authenticator to continue.|
|200|`ADMIN_OTP_REQUIRED`|Verification is required to continue.|
|200|`ADMIN_PERMISSIONS_RETRIEVED`|Permission catalog retrieved successfully.|
|200|`ADMIN_PROFILE_RETRIEVED`|Administrator profile retrieved successfully.|
|200|`ADMIN_REAUTHENTICATED`|Identity verified for this action.|
|200|`ADMIN_RECOVERY_CODES_REGENERATED`|New recovery codes issued. Save them securely.|
|200|`ADMIN_ROLES_ASSIGNED`|Administrator roles updated successfully.|
|200|`ADMIN_ROLES_RETRIEVED`|Administrator roles retrieved successfully.|
|201|`ADMIN_ROLE_CREATED`|Administrator role created successfully.|
|200|`ADMIN_ROLE_DELETED`|Administrator role removed successfully.|
|200|`ADMIN_ROLE_RETRIEVED`|Administrator role retrieved successfully.|
|200|`ADMIN_ROLE_UPDATED`|Administrator role updated successfully.|
|200|`ADMIN_SESSIONS_RETRIEVED`|Administrator sessions retrieved successfully.|
|200|`ADMIN_SESSION_REFRESHED`|Session refreshed successfully.|
|200|`ADMIN_TEAM_RETRIEVED`|Administrator team retrieved successfully.|
|200|`ADMIN_TOTP_REQUIRED`|Enter your authenticator code to continue.|
|200|`APPROVALS_RETRIEVED`|Approval requests retrieved successfully.|
|202|`APPROVAL_ACCEPTED`|Approval accepted. Execution is pending.|
|200|`APPROVAL_REJECTED`|Approval request rejected.|
|202|`APPROVAL_REQUIRED`|Independent approval is required before this change can be applied.|
|200|`APPROVAL_RETRIEVED`|Approval request retrieved successfully.|
|200|`CSRF_TOKEN_ISSUED`|Request verification initialized.|
|200|`DISCOVERY_CANDIDATES_RETRIEVED`|Discovery candidates retrieved successfully.|
|200|`ENVIRONMENTS_RETRIEVED`|Available environments retrieved successfully.|
|200|`INVITATIONS_RETRIEVED`|Invitation statuses retrieved successfully.|
|200|`INVITATION_ACCEPTED`|Verification succeeded. Complete the required enrollment.|
|200|`OPERATION_RETRIEVED`|Operation status retrieved successfully.|
|200|`ORGANIZATIONS_RETRIEVED`|Organizations retrieved successfully.|
|200|`ORGANIZATION_RETRIEVED`|Organization retrieved successfully.|
|200|`OWNER_CAPABILITIES_RETRIEVED`|Authorized capabilities retrieved successfully.|
|200|`OWNER_CHANGE_APPLIED`|The approved change has been applied.|
|200|`OWNER_READY`|User management is ready.|
|200|`SERVICES_RETRIEVED`|Services retrieved successfully.|
|200|`SERVICE_RETRIEVED`|Service retrieved successfully.|
|403|`ADMIN_ACCESS_DISABLED`|Administrator access is not available.|
|409|`APPROVAL_ALREADY_DECIDED`|This approval request has already been decided.|
|409|`APPROVAL_EXPIRED`|This approval request has expired.|
|401|`AUTHENTICATION_REQUIRED`|Please sign in to continue.|
|401|`CHALLENGE_INVALID`|Verification failed or expired. Start again.|
|409|`DEPENDENCY_REQUIRED`|This change requires an independent owner integrity check.|
|409|`IDEMPOTENCY_CONFLICT`|This request key has already been used for a different change.|
|403|`INDEPENDENT_APPROVER_REQUIRED`|A different eligible administrator must decide this request.|
|500|`INTERNAL_ERROR`|An unexpected error occurred. Refer to the request ID for support.|
|401|`INVALID_CREDENTIALS`|Unable to verify the supplied credentials.|
|400|`INVALID_REQUEST`|The request is invalid.|
|401|`INVITATION_INVALID`|This invitation cannot be used. Request a new invitation.|
|409|`LAST_SUPER_ADMIN`|The last active Super Admin cannot be removed.|
|405|`METHOD_NOT_ALLOWED`|This method is not supported.|
|409|`NO_ELIGIBLE_APPROVER`|An independent eligible approver is unavailable.|
|403|`ORIGIN_DENIED`|Request verification failed.|
|413|`PAYLOAD_TOO_LARGE`|The request exceeds the allowed size.|
|403|`PERMISSION_DENIED`|You do not have permission to perform this action.|
|429|`RATE_LIMIT_EXCEEDED`|Too many requests. Please try again later.|
|403|`REAUTHENTICATION_REQUIRED`|Verify your identity again to continue.|
|409|`RESOURCE_CONFLICT`|The requested change conflicts with the current resource state.|
|404|`RESOURCE_NOT_FOUND`|The requested resource was not found.|
|503|`SERVICE_UNAVAILABLE`|This service is temporarily unavailable.|
|401|`SESSION_EXPIRED`|Your session has expired. Sign in again.|
|415|`UNSUPPORTED_MEDIA_TYPE`|This content type is unsupported.|
|409|`UNSUPPORTED_SCOPE`|This action is unavailable for the selected scope.|
|502|`UPSTREAM_INVALID_RESPONSE`|A connected service returned an invalid response.|
|504|`UPSTREAM_TIMEOUT`|The connected service did not respond in time.|
|422|`VALIDATION_ERROR`|Please correct the highlighted fields.|
|409|`VERSION_CONFLICT`|This record has changed. Refresh and try again.|

## Validation feedback

At most ten field issues are returned. Unrecognized fields never echo user-supplied names. Unmatched validation issues use the closed invalid-format message.

|Constraint or field|Issue code|Message|
|---|---|---|
|confirm|`CONFIRMATION_REQUIRED`|Confirm this action to continue.|
|cursor|`INVALID_CURSOR`|Refresh the list and try again.|
|extra_forbidden|`UNEXPECTED_FIELD`|This field is not supported.|
|greater_than_equal|`OUT_OF_RANGE`|Use a value within the permitted range.|
|int_type|`INVALID_TYPE`|Use the required data type.|
|less_than_equal|`OUT_OF_RANGE`|Use a value within the permitted range.|
|literal_error|`INVALID_CHOICE`|Select a supported value.|
|missing|`REQUIRED`|This field is required.|
|reason|`REASON_REQUIRED`|Provide a meaningful reason.|
|string_too_long|`INVALID_LENGTH`|Use the permitted length.|
|string_too_short|`INVALID_LENGTH`|Use the permitted length.|
|string_type|`INVALID_TYPE`|Use the required data type.|
