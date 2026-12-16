# FootPath Cebu backend audit and integration verification

16 December 2026 · Local engineering record · No publication or deployment

## 1. Executive Summary

The coverage inventory contains 31 feature groups, including one absent scout workflow. All 106 application API method and path pairs on 76 paths produced at least one successful response on isolated data. The audit identified and corrected 13 distinct failure modes or configuration defects. Section 3 counts root causes once, independently of how many routes or tests were affected.

The source inventory grew from 239 to 246 backend files, including 206 Python files and 51 numbered migrations. The review combined a recursive source and reference scan, Python syntax trees, Django URL resolution, model metadata, targeted implementation reads, test traces and focused failure reproduction. Generated CSS, package lock data and binary assets were outside the source count. The read-only Flutter inventory covered 324 Dart files under `footpath_cebu/lib`. Counts describe coverage, not an assertion of exhaustive line-by-line human review.

No unresolved local merge blocker was found. The conclusion applies to tested workflows. Real provider delivery, hosting limits, device behavior and production-scale performance require separate verification. No production data or delivered messages were used.

## 2. Complete Feature Audit Matrix

File paths in backend tables are relative to `backend/`. API numbers refer to section 4. A passing request establishes the observed case only. Portal and administrator route details follow the API inventory.

| Module | Feature | Endpoint | Files Inspected | Issue Found | Correction | Test Result | Status |
|---|---|---|---|---|---|---|---|
| Access | Firebase authentication and profile restoration | 205 | accounts/authentication.py, accounts/views.py | Outages and invalid identities conflated | Map infrastructure to 503 and invalid sessions to 401 | Revocation, disabled user and localhost bearer tests | Fixed and Verified |
| Access | Role, tenancy, admin lifecycle | 209-210 216-217 305 | accounts/views.py, accounts/serializers.py, academy/view_administration.py | No new failure | Retain role checks and account restrictions | Provisioning fakes, deactivation, wrong role | Verified Working |
| Clubs | Registration and approval | 307 | portal/api_views.py, portal/forms.py, accounts/admin.py | Live approval requires Firebase | Keep provider isolated | Registration suite and Chrome review scenarios | Partially Verified |
| Clubs | Admin management and license edits | 211-215 | accounts/serializers.py, accounts/admin.py, accounts/validators.py | Original bytes saved after validation | Persist rewritten licenses | Both admin inputs and club round trip | Fixed and Verified |
| Coaches | Provisioning, roster and retirement | 203 222-224 | accounts/view_registration.py, accounts/registration_service.py, academy/view_people.py | Live identity operations untested | No business rule change | Coordinator people tests | Partially Verified |
| Players | Registration, receipt replay and profile | 204 221 225 227 | accounts/registration_service.py, academy/view_players.py | External identities simulated | Preserve registration receipt | Replay, conflicts, profile GET and position update | Partially Verified |
| Guardians | Availability, linking and linked players | 202 218-220 226 | accounts/serializers.py, accounts/views.py, academy/view_players.py | Missing full round trip coverage | Added link, duplicate, unlink tests | API round trips pass | Verified Working |
| Privacy | PIN setup, reset, lockout and grants | 228-231 | academy/pin_service.py, academy/player_unlock.py, academy/view_players.py | Object payload assumptions | Validate object access | Wrong PIN, lockout and guardian grant | Fixed and Verified |
| Media | Coach and player photo replacement | 206 304 306 | academy/storage.py, accounts/views.py, academy/view_administration.py, portal/views.py | Shared file keys and premature deletion | Version keys and defer cleanup | Failed audit retains old photo | Fixed and Verified |
| Development | Age tiers and position assignment | 239 242-243 | academy/view_administration.py, academy/serializer_players.py | Coverage gap on position write | Read back assigned position via stats catalog | Tier boundaries and coach update | Verified Working |
| Development | Assessment framework, scoring and history | 232-236 | academy/assessment_framework.py, academy/player_stats.py, academy/view_players.py | No successful stats POST in baseline trace | Added catalog-driven assessment | 201 and history readback | Verified Working |
| Analytics | Growth, match history and squad dashboard | 237-238 244 | academy/view_match_analysis.py, academy/view_matches.py | Calendar errors and query growth | Validate dates and join fixture bracket | Date errors 400, constant query count | Fixed and Verified |
| Academic | Eligibility and restricted history | 240-241 | academy/view_disputes.py, academy/eligibility_service.py | No new failure | Retain school and role checks | Applicable flag, cross-club and role coverage | Verified Working |
| Training | Schedule, edit, cancel and conflicts | 277-280 | academy/view_training.py | No new failure | Keep conflict responses | 201, 204 and 409 paths | Verified Working |
| Training | Session confirmations | 281-282 | academy/view_training.py | Bad IDs reached ORM | Validate before lookup | Create, repeat and validation | Fixed and Verified |
| Attendance | Roll call, history, revision and replay | 274-276 | academy/attendance_service.py, academy/view_training.py | Malformed filter values | Validate player IDs | HTTP replay produced one history entry | Fixed and Verified |
| Care | Report, edit and withdrawal | 287-292 | academy/view_injuries.py, academy/serializer_workflows.py | Bad ID or payload shape | Reject before lookup | 201, 400, edits and cascade | Fixed and Verified |
| Care | Certificate and photo storage | 288 291 293 | config/upload_security.py, academy/view_injuries.py | Decoder dimension exception | Return field error | PDF, JPEG, PNG and rollback | Fixed and Verified |
| Care | Review, recovery and archival | 294-297 | academy/injury_service.py | No new failure | Keep approval boundaries | HTTP confirm, request, approve and archive | Verified Working |
| Tournaments | Draft, publication and schedule document | 245-252 | academy/view_tournaments.py, portal/view_tournaments.py, academy/storage.py | Local replacement deleted originals | Unique keys and commit callbacks | Draft lifecycle and deferred removal | Fixed and Verified |
| Tournaments | Fixtures and result handoff | 253-256 | academy/view_tournaments.py, portal/view_tournaments.py | No new failure | Preserve linked match | Schedule and match enforcement tests | Verified Working |
| Tournaments | Brackets, candidates and squads | 257-263 | academy/view_tournament_brackets.py | No new failure | Preserve eligibility and publication | Candidate, draft, conflict and publish tests | Verified Working |
| Matches | Results, rosters and events | 264-271 | academy/view_matches.py, academy/_view_support.py | Partial writes and inconsistent score edits | Atomic writes, locking and score checks | Rollback, correction, HTTP match and summary | Fixed and Verified |
| Matches | Coach ratings and removal | 272-273 | academy/view_matches.py | Write boundary shared with performance edits | Atomic updates | Coach rating create and delete | Fixed and Verified |
| Disputes | Open, inspect, respond and manage status | 283-286 | academy/view_disputes.py, academy/dispute_service.py | Missing detail success case | Added thread retrieval | Open and fetch, same-club checks | Verified Working |
| Notifications | Device and inbox lifecycle | 298-303 | academy/view_notifications.py, academy/notifications.py | No new failure | Keep owner scope | HTTP inbox and read, retry suite | Verified Working |
| Delivery | Real push, registration email and credentials | Non-API | academy/management/commands/deliver_notifications.py, portal/registration_notifications.py | Live delivery excluded | In-memory email and test doubles | Failure handling covered locally | External Dependency Blocked |
| Web | Coordinator portal and Django administration | Non-API | portal/views.py, portal/view_tournaments.py, accounts/admin.py, academy/admin.py, console/ | Some generated views inspected only | Record route-level limits | Django client and browser review | Partially Verified |
| Infrastructure | Health, readiness and database failures | 207-208 | accounts/views.py, config/api_errors.py, config/settings.py | Driver errors returned generic failures | Retryable 503 | Readiness, SQLite and PostgreSQL tests | Fixed and Verified |
| Infrastructure | Upload worker timeout | Non-API | Dockerfile, ../compose.production.yml | 60 seconds vs 120 seconds for storage | Increase worker timeout to 180 seconds | Static command consistency assertion | Fixed and Verified |
| Scouting | Dedicated scout report workflow | Non-API | accounts/models.py, academy/models.py, academy/urls.py | No distinct role, model or route in this tree | No scope expansion | No runnable contract | Not Implemented |

## 3. Network and Server Error Report

| Error | Root Cause | Affected Feature | File and Line | Applied Fix | Verification |
|---|---|---|---|---|---|
| D01 ID conversion exception | Non-numeric, negative, zero or out-of-range values reached lookups | Attendance, confirmations, injury | academy/request_validation.py:16 | Require positive bounded integers | RequestValidationTests and HTTP 400 |
| D02 Invalid calendar date | Calendar parser can throw on impossible dates | Growth and match history | academy/request_validation.py:29 | Normalize to a field error | Both from and to produce 400 |
| D03 Attribute error | Non-object JSON passed to mapping operations | Injury, matches, confirmations | academy/request_validation.py:9 | Guard object-only endpoints, keep valid array contracts | List and scalar payloads yield 400 |
| D04 Session loss or unhandled provider error | Provider outages and invalid identities shared incorrect exception handling | Firebase bearer requests | accounts/authentication.py:26 | Separate unavailable provider from expired, revoked, missing and disabled accounts | AuthenticationAvailabilityTests, 401 and 503 |
| D05 Database exception | DRF had no response mapping for connection errors | API data access | config/api_errors.py:10 | Map OperationalError and InterfaceError to generic 503 | DatabaseAvailabilityTests, no driver details |
| D06 Partial match write | Audit failure after save left committed state | Matches and performances | academy/view_matches.py:65 | Atomic result and performance writes, parent locking | Forced audit failure, no extra match or performance |
| D07 Contradictory scores | Match totals editable below recorded events | Results | academy/view_matches.py:136 | Compare against credited goals and maximum conceded | Rejected 400, allowed after event removal |
| D08 Extra query per match | Nested serializer dereferenced an unloaded bracket | History, roster and performances | academy/view_match_analysis.py:80 | Select related fixture and bracket | One vs five appearances went from 4 vs 8 queries to equal counts |
| D09 Lost replacement data | Fixed object name, remote upsert and local pre-delete | Photos and schedules | academy/storage.py:106 | Unique version keys and no overwrite | Local deletion spy, remote URL and header assertions |
| D10 Early cleanup and inconsistent photo reference | Delete or save occurred before audit and transaction completion | API and portal replacements | academy/storage.py:76 | Defer retirement to commit and clean failed replacement in save block | Coach audit rollback and schedule removal callback |
| D11 Decoder rejection escaped validation | Pillow pixel exception outside the handled types | All images | config/upload_security.py:76 | Map dimension exceptions to validation | Injected decoder rejection, 400 and no injury row |
| D12 Original license bytes persisted | Admin validated without keeping sanitized output | Admin API and site | accounts/serializers.py:89, accounts/admin.py:256 | Return re-encoded file from both paths | Trailing fixture data removed from both |
| D13 Worker timeout mismatch | Worker configured for 60 s vs storage timeout 120 s | Deployment upload handlers | Dockerfile:35, ../compose.production.yml:10 | Set both worker limits to 180 s | Both command values asserted above storage timeout. No live timeout reproduced |

Validation failures should remain actionable client responses. Incorrect requests, forbidden operations, stale revisions and dependency failures remain distinct. An API 503 does not establish that the upstream service has recovered. A transaction or network interruption can leave a write outcome unknown. Reconcile state or reuse a supported idempotency key before retrying a write.

## 4. Complete API Inventory

The numbers follow local resolver order. Paths and verbs are the identifiers. Staff means a club coach or coordinator, or a platform administrator. Scoped includes staff, the player and a linked guardian as allowed by each view. A guardian may need an X-Player-Unlock grant. Club checks apply to non-admin staff. The response column shows representative successful fields or media. Status codes are observed responses from the Django client suite, including deliberate error cases. The status refers to the local contract. Provider limitations are listed in section 12.

| HTTP Method | Endpoint | Expected Role | Request Format | Expected Response | Status |
|---|---|---|---|---|---|
| POST | 202 `/api/coordinator/guardians/check/` · accounts/view_registration.py:28 | Coordinator | JSON · Guardian identity | 200 available | Verified Working · 200, 409 |
| POST | 203 `/api/coordinator/member-registrations/` · accounts/view_registration.py:40 | Coordinator | JSON · Member registration | 200/201 memberId, coordinatorId, role, name, email … | Verified Working · 200, 201, 400, 403, 409 |
| POST | 204 `/api/coordinator/player-registrations/` · accounts/view_registration.py:64 | Coordinator | JSON · Player and guardian registration | 200/201 playerId, guardianId, coordinatorId, guardianCreated, guardianEmail … | Verified Working · 200, 201, 400, 403, 409, 503 |
| GET | 205 `/api/auth/me/` · accounts/views.py:66 | Signed in | No body | 200 id, firebase_uid, email, first_name, middle_initial … | Fixed and Verified · 200, 401, 429, 503 |
| POST | 206 `/api/auth/me/photo/` · accounts/views.py:77 | Coach | Multipart photo | 200 id, firebase_uid, email, first_name, middle_initial … | Fixed and Verified · 200, 403 |
| GET | 207 `/api/health/` · accounts/views.py:110 | Public | No body | 200 status | Verified Working · 200 |
| GET | 208 `/api/ready/` · accounts/views.py:117 | Public | No body | 200 status, checks | Verified Working · 200, 503 |
| GET | 209 `/api/admin/users/` · accounts/views.py · AdminUserListCreateView | Admin | No body | 200 array id, firebase_uid, email, first_name, middle_initial … | Verified Working · 200, 403 |
| POST | 210 `/api/admin/users/` · accounts/views.py · AdminUserListCreateView | Admin | JSON · Account details | 201 user, temporary_password, note | Verified Working · 201, 400, 403 |
| GET | 211 `/api/admin/clubs/` · accounts/views.py · AdminClubListCreateView | Admin | No body | 200 array id, name, slug, club_type, is_active … | Verified Working · 200 |
| POST | 212 `/api/admin/clubs/` · accounts/views.py · AdminClubListCreateView | Admin | JSON or multipart club fields, optional coach_license | 201 id, name, slug, club_type, is_active … | Fixed and Verified · 201, 403 |
| GET | 213 `/api/admin/clubs/<int:pk>/` · accounts/views.py · AdminClubDetailView | Admin | No body | 200 id, name, slug, club_type, is_active … | Verified Working · 200 |
| PUT | 214 `/api/admin/clubs/<int:pk>/` · accounts/views.py · AdminClubDetailView | Admin | JSON or multipart club fields, optional coach_license | 200 id, name, slug, club_type, is_active … | Fixed and Verified · 200 |
| PATCH | 215 `/api/admin/clubs/<int:pk>/` · accounts/views.py · AdminClubDetailView | Admin | JSON or multipart club fields, optional coach_license | 200 id, name, slug, club_type, is_active … | Fixed and Verified · 200 |
| POST | 216 `/api/admin/coordinators/` · accounts/views.py:242 | Admin | JSON · Club and coordinator | 201 user, temporary_password, note | Verified Working · 201, 400 |
| PATCH | 217 `/api/admin/users/<int:pk>/` · accounts/views.py:279 | Admin | JSON · User changes | 200 user, temporary_password, note | Verified Working · 200, 400, 403, 404 |
| GET | 218 `/api/admin/guardian-links/` · accounts/views.py · AdminGuardianLinkListCreateView | Admin | No body | 200 array id, guardian, player, created_at | Verified Working · 200, 403 |
| POST | 219 `/api/admin/guardian-links/` · accounts/views.py · AdminGuardianLinkListCreateView | Admin | JSON · guardian_id, player_id | 201 id, guardian, player, created_at | Verified Working · 201, 400 |
| DELETE | 220 `/api/admin/guardian-links/<int:pk>/` · accounts/views.py · AdminGuardianLinkDestroyView | Admin | No body | 204 empty | Verified Working · 204 |
| GET | 221 `/api/players/` · academy/view_players.py:83 | Staff | No body | 200 array id, name, age, classYear, ageTier … | Verified Working · 200, 403 |
| GET | 222 `/api/club-members/` · academy/view_players.py:107 | Coordinator | Query · role | 200 array id, name, role, roleDisplay, email … | Verified Working · 200 |
| GET | 223 `/api/coordinator/people/<str:role>/<int:person_id>/` · academy/view_people.py:148 | Coordinator | No body | 200 id, role, roleDisplay, firstName, middleInitial … | Verified Working · 200, 403, 404 |
| DELETE | 224 `/api/coordinator/people/<str:role>/<int:person_id>/` · academy/view_people.py:163 | Coordinator | No body | 204 empty | Verified Working · 204, 403, 409 |
| GET | 225 `/api/players/me/` · academy/view_players.py:189 | Player | No body | 200 id, name, age, classYear, ageTier … | Verified Working · 200, 403 |
| GET | 226 `/api/players/linked/` · academy/view_players.py:200 | Guardian | No body | 200 array id, name, ageTier | Verified Working · 200 |
| GET | 227 `/api/players/<int:player_id>/profile/` · academy/view_players.py:212 | Scoped | No body | 200 id, name, age, classYear, ageTier … | Verified Working · 200, 403 |
| GET | 228 `/api/players/<int:player_id>/pin/` · academy/view_players.py:275 | Self, linked guardian, coordinator, admin | No body | 200 hasPin, locked, lockedUntil | Verified Working · 200, 403 |
| PUT | 229 `/api/players/<int:player_id>/pin/` · academy/view_players.py:281 | Self or guardian for initial setup | JSON · pin, currentPin if set | 200 hasPin, locked, lockedUntil, unlockToken | Verified Working · 200, 400 |
| POST | 230 `/api/players/<int:player_id>/pin/verify/` · academy/view_players.py:317 | Self or linked guardian | JSON · pin | 200 verified, unlockToken | Verified Working · 200, 400, 423 |
| POST | 231 `/api/players/<int:player_id>/pin/reset/` · academy/view_players.py:350 | Guardian with recent sign-in, coordinator or admin | JSON · Reset action | 200 hasPin, locked, lockedUntil | Verified Working · 200, 403 |
| GET | 232 `/api/players/<int:player_id>/assessment/` · academy/view_players.py:386 | Staff | No body | 200 framework, latestAssessment | Verified Working · 200, 403 |
| PUT | 233 `/api/players/<int:player_id>/assessment/` · academy/view_players.py:413 | Coach | JSON · Assessment scores | 200 id, name, age, classYear, ageTier … | Verified Working · 200, 400, 403 |
| GET | 234 `/api/players/<int:player_id>/assessment-history/` · academy/view_players.py:539 | Scoped | No body | 200 array id, playerId, assessedByRole, position, ratings … | Verified Working · 200, 403 |
| GET | 235 `/api/players/<int:player_id>/stats/` · academy/view_players.py:629 | Scoped | No body | 200 catalog, latestCompatibleStats, comparison, history, legacyStatsHistory … | Verified Working · 200 |
| POST | 236 `/api/players/<int:player_id>/stats/` · academy/view_players.py:648 | Coach | JSON · catalogVersion, scores, reason, coachNotes | 201 assessment, comparison | Verified Working · 201, 400 |
| GET | 237 `/api/players/<int:player_id>/match-statistics/` · academy/view_match_analysis.py:66 | Scoped | Query · from, to, range | 200 playerId, playerName, range, summary, performances | Fixed and Verified · 200, 400, 403 |
| GET | 238 `/api/players/<int:player_id>/growth/` · academy/view_match_analysis.py:136 | Scoped | No body | 200 playerId, playerName, position, filter, assessments … | Fixed and Verified · 200, 400, 403 |
| PUT | 239 `/api/players/<int:player_id>/position/` · academy/view_players.py:709 | Coach | JSON · position | 200 id, name, age, classYear, ageTier … | Verified Working · 200, 400 |
| GET | 240 `/api/players/<int:player_id>/eligibility-history/` · academy/view_disputes.py:174 | Self, linked guardian, coordinator, admin | No body | 200 array id, oldStatus, newStatus, changedAt, changedBy | Verified Working · 200, 403, 404 |
| PUT | 241 `/api/players/<int:player_id>/eligibility/` · academy/view_disputes.py:212 | Coordinator or admin | JSON · Eligibility fields | 200 id, name, age, classYear, ageTier … | Verified Working · 200, 403 |
| GET | 242 `/api/age-tiers/` · academy/view_administration.py:101 | Signed in | No body | 200 array tier, minAge, maxAge | Verified Working · 200 |
| PUT | 243 `/api/age-tiers/` · academy/view_administration.py:107 | Admin | JSON · Tier array | 200 array tier, minAge, maxAge | Verified Working · 200, 400, 403 |
| GET | 244 `/api/progress/squad/` · academy/view_match_analysis.py:321 | Staff | No body | 200 array id, name, position, ageTier, present … | Verified Working · 200, 403 |
| GET | 245 `/api/tournament-schedules/` · academy/view_tournaments.py:76 | Signed in | No body | 200 array id, title, venue, startsOn, isPublished … | Verified Working · 200 |
| POST | 246 `/api/tournament-schedules/` · academy/view_tournaments.py:113 | Coordinator | JSON or multipart draft, optional document | 201 id, title, venue, startsOn, isPublished … | Verified Working · 201, 403 |
| GET | 247 `/api/tournament-schedules/<int:schedule_id>/` · academy/view_tournaments.py:197 | Coordinator | No body | 200 id, title, venue, startsOn, isPublished … | Verified Working · 200, 404 |
| PATCH | 248 `/api/tournament-schedules/<int:schedule_id>/` · academy/view_tournaments.py:202 | Coordinator | JSON · Schedule edits | 200 id, title, venue, startsOn, isPublished … | Verified Working · 200, 400, 403 |
| DELETE | 249 `/api/tournament-schedules/<int:schedule_id>/` · academy/view_tournaments.py:238 | Coordinator | No body | 204 empty | Fixed and Verified · 204, 400 |
| POST | 250 `/api/tournament-schedules/<int:schedule_id>/publish/` · academy/view_tournaments.py:257 | Coordinator | JSON · Publication confirmation | 200 id, title, venue, startsOn, isPublished … | Verified Working · 200, 400, 409 |
| POST | 251 `/api/tournament-schedules/<int:schedule_id>/document/` · academy/view_tournaments.py:271 | Coordinator | Multipart document | 200 id, title, venue, startsOn, isPublished … | Fixed and Verified · 200, 400 |
| DELETE | 252 `/api/tournament-schedules/<int:schedule_id>/document/` · academy/view_tournaments.py:313 | Coordinator | No body | 204 empty | Fixed and Verified · 204 |
| POST | 253 `/api/tournament-schedules/<int:schedule_id>/fixtures/` · academy/view_tournaments.py:335 | Coordinator | JSON · Fixture | 201 id, title, venue, startsOn, isPublished … | Verified Working · 201, 403, 404 |
| PATCH | 254 `/api/tournament-fixtures/<int:fixture_id>/` · academy/view_tournaments.py:401 | Coordinator | JSON · Fixture edits | 200 id, title, venue, startsOn, isPublished … | Verified Working · 200, 400 |
| DELETE | 255 `/api/tournament-fixtures/<int:fixture_id>/` · academy/view_tournaments.py:451 | Coordinator | No body | 204 empty | Verified Working · 204, 400 |
| POST | 256 `/api/tournament-fixtures/<int:fixture_id>/result/` · academy/view_tournaments.py:471 | Coordinator | JSON · Result and performances | 200 id, title, venue, startsOn, isPublished … | Verified Working · 200, 400 |
| POST | 257 `/api/tournament-schedules/<int:schedule_id>/brackets/` · academy/view_tournament_brackets.py:59 | Coordinator | JSON · Bracket | 201 id, title, venue, startsOn, isPublished … | Verified Working · 201, 400, 404 |
| PATCH | 258 `/api/tournament-brackets/<int:bracket_id>/` · academy/view_tournament_brackets.py:100 | Coordinator | JSON · Bracket edits | 200 id, title, venue, startsOn, isPublished … | Verified Working · 200, 400 |
| DELETE | 259 `/api/tournament-brackets/<int:bracket_id>/` · academy/view_tournament_brackets.py:165 | Coordinator | No body | 204 empty | Verified Working · 204, 400 |
| GET | 260 `/api/tournament-brackets/<int:bracket_id>/squad/` · academy/view_tournament_brackets.py:236 | Scoped | No body | 200 id, bracketId, status, publishedAt, entries | Verified Working · 200, 404 |
| PUT | 261 `/api/tournament-brackets/<int:bracket_id>/squad/` · academy/view_tournament_brackets.py:272 | Coach | JSON · Squad entries | 200 id, bracketId, status, publishedAt, entries | Verified Working · 200, 400, 403, 404, 409 |
| GET | 262 `/api/tournament-brackets/<int:bracket_id>/squad/candidates/` · academy/view_tournament_brackets.py:361 | Coach or coordinator | No body | 200 array playerId, playerName, currentPosition, eligibility, eligibilityCode … | Verified Working · 200 |
| POST | 263 `/api/tournament-brackets/<int:bracket_id>/squad/publish/` · academy/view_tournament_brackets.py:409 | Coach | JSON · Publish action | 200 id, bracketId, status, publishedAt, entries | Verified Working · 200, 400, 409 |
| GET | 264 `/api/matches/` · academy/view_matches.py:54 | Staff | No body | 200 array id, opponent, competition, playedOn, venue … | Verified Working · 200 |
| POST | 265 `/api/matches/` · academy/view_matches.py:64 | Coordinator | JSON · Match and score | 201 id, opponent, competition, playedOn, venue … | Fixed and Verified · 201, 400, 403 |
| GET | 266 `/api/matches/<int:match_id>/` · academy/view_matches.py:105 | Staff | No body | 200 id, opponent, competition, playedOn, venue … | Verified Working · 200 |
| PUT | 267 `/api/matches/<int:match_id>/` · academy/view_matches.py:116 | Coordinator | JSON · Match edits | 200 id, opponent, competition, playedOn, venue … | Fixed and Verified · 200, 400 |
| GET | 268 `/api/matches/<int:match_id>/performances/` · academy/view_matches.py:154 | Staff | No body | 200 array id, playerId, playerName, match, position … | Fixed and Verified · 200 |
| GET | 269 `/api/matches/<int:match_id>/roster/` · academy/view_matches.py:181 | Staff | Query · includeOutOfSquad | 200 array id, name, registeredPosition, tournamentPosition, inTournamentSquad … | Verified Working · 200, 403 |
| PUT | 270 `/api/matches/<int:match_id>/performances/<int:player_id>/` · academy/view_matches.py:286 | Coordinator | JSON · Position and match events | 200/201 id, playerId, playerName, match, position … | Fixed and Verified · 200, 201, 400, 404, 409 |
| DELETE | 271 `/api/matches/<int:match_id>/performances/<int:player_id>/` · academy/view_matches.py:446 | Coordinator | Query · confirmRated | 204 empty | Fixed and Verified · 204 |
| PUT | 272 `/api/matches/<int:match_id>/performances/<int:player_id>/rating/` · academy/view_matches.py:475 | Coach | JSON · coachRating, optional notes | 200 id, playerId, playerName, match, position … | Fixed and Verified · 200, 404 |
| DELETE | 273 `/api/matches/<int:match_id>/performances/<int:player_id>/rating/` · academy/view_matches.py:509 | Coach | No body | 204 empty | Fixed and Verified · 204 |
| GET | 274 `/api/attendance/` · academy/view_training.py:64 | Scoped | Query · player | 200 array playerId, sessionId, status, effort, performanceScore … | Fixed and Verified · 200, 400, 403 |
| GET | 275 `/api/attendance/session/<int:session_id>/` · academy/view_training.py:89 | Staff | No body | 200 array playerId, sessionId, status, effort, performanceScore … | Verified Working · 200, 403, 404, 409 |
| POST | 276 `/api/attendance/session/<int:session_id>/` · academy/view_training.py:108 | Coach | JSON · records, optional Idempotency-Key and If-Match headers | 200 array playerId, sessionId, status, effort, performanceScore … | Verified Working · 200, 400, 403, 404, 409 |
| GET | 277 `/api/training-sessions/` · academy/view_training.py:167 | Signed in | Query · period | 200 array id, title, ageTiers, date, startTime … | Verified Working · 200, 400 |
| POST | 278 `/api/training-sessions/` · academy/view_training.py:180 | Coach | JSON · Session and age tiers | 201 id, title, ageTiers, date, startTime … | Verified Working · 201, 400, 403, 409 |
| PUT | 279 `/api/training-sessions/<int:pk>/` · academy/view_training.py:242 | Coach | JSON · Session edits | 200 id, title, ageTiers, date, startTime … | Verified Working · 200, 400, 403, 409 |
| DELETE | 280 `/api/training-sessions/<int:pk>/` · academy/view_training.py:319 | Coach | No body | 204 empty | Verified Working · 204, 403, 409 |
| GET | 281 `/api/session-confirmations/` · academy/view_training.py:378 | Scoped | Query · player | 200 array sessionId, playerId, status, respondedAt | Fixed and Verified · 200, 400, 403 |
| POST | 282 `/api/session-confirmations/` · academy/view_training.py:391 | Player | JSON · sessionId and status | 200/201 sessionId, playerId, status, respondedAt | Fixed and Verified · 200, 201, 400, 403, 409 |
| GET | 283 `/api/disputes/` · academy/view_disputes.py:61 | Staff | No body | 200 array id, raisedByName, subjectPlayerId, subjectPlayerName, category … | Verified Working · 200, 403 |
| POST | 284 `/api/disputes/` · academy/view_disputes.py:82 | Coach | JSON · Category, summary and detail | 201 id, raisedByName, subjectPlayerId, subjectPlayerName, category … | Verified Working · 201, 400, 403 |
| GET | 285 `/api/disputes/<int:pk>/` · academy/view_disputes.py:111 | Staff | No body | 200 id, raisedByName, subjectPlayerId, subjectPlayerName, category … | Verified Working · 200, 403 |
| POST | 286 `/api/disputes/<int:pk>/responses/` · academy/view_disputes.py:135 | Staff | JSON · Reply and optional status | 201 id, raisedByName, subjectPlayerId, subjectPlayerName, category … | Verified Working · 201, 400, 403 |
| GET | 287 `/api/injuries/` · academy/view_injuries.py:148 | Scoped | Query · player / includeArchived | 200 array id, playerId, playerName, description, injuryType … | Fixed and Verified · 200, 400, 403, 503 |
| POST | 288 `/api/injuries/` · academy/view_injuries.py:159 | Player, guardian, coach or coordinator | JSON or multipart report, optional attachment | 201 id, playerId, playerName, description, injuryType … | Fixed and Verified · 201, 400 |
| GET | 289 `/api/injuries/reportable-players/` · academy/view_injuries.py:193 | Coach or coordinator | No body | 200 array id, name, ageTier | Verified Working · 200 |
| GET | 290 `/api/injuries/<int:pk>/` · academy/view_injuries.py:214 | Scoped | No body | 200 id, playerId, playerName, description, injuryType … | Verified Working · 200, 403 |
| PUT | 291 `/api/injuries/<int:pk>/` · academy/view_injuries.py:224 | Pending reporter or coordinator, confirmed coordinator | JSON or multipart report, optional attachment | 200 id, playerId, playerName, description, injuryType … | Fixed and Verified · 200, 400, 403 |
| DELETE | 292 `/api/injuries/<int:pk>/` · academy/view_injuries.py:259 | Pending reporter or coordinator | No body | 204 empty | Verified Working · 204, 403 |
| GET | 293 `/api/injuries/<int:pk>/attachment/` · academy/view_injuries.py:276 | Scoped | No body | 200 PDF / JPEG / PNG bytes | Verified Working · 200, 403, 404 |
| POST | 294 `/api/injuries/<int:pk>/review/` · academy/view_injuries.py:297 | Coordinator | JSON · action and optional reason | 200 id, playerId, playerName, description, injuryType … | Verified Working · 200, 400, 403 |
| POST | 295 `/api/injuries/<int:pk>/archive/` · academy/view_injuries.py:308 | Coordinator | JSON · Archive action | 200 id, playerId, playerName, description, injuryType … | Verified Working · 200, 400 |
| POST | 296 `/api/injuries/<int:pk>/status-updates/` · academy/view_injuries.py:316 | Player, guardian or coach | JSON · proposedStatus and optional date/notes | 201 id, proposedStatus, proposedResolvedOn, notes, reviewStatus … | Verified Working · 201, 400 |
| POST | 297 `/api/injuries/<int:pk>/status-updates/<int:update_id>/review/` · academy/view_injuries.py:333 | Coordinator | JSON · action and optional reason | 200 id, playerId, playerName, description, injuryType … | Verified Working · 200, 400 |
| POST | 298 `/api/devices/` · academy/view_notifications.py:26 | Signed in | JSON · Device registration | 204 empty | Verified Working · 204, 400 |
| DELETE | 299 `/api/devices/` · academy/view_notifications.py:40 | Signed in | JSON · Device token | 204 empty | Verified Working · 204 |
| GET | 300 `/api/notifications/` · academy/view_notifications.py:52 | Signed in | No body | 200 array id, type, title, body, data … | Verified Working · 200 |
| GET | 301 `/api/notifications/unread-count/` · academy/view_notifications.py:59 | Signed in | No body | 200 count | Verified Working · 200 |
| POST | 302 `/api/notifications/read-all/` · academy/view_notifications.py:83 | Signed in | JSON · Read all action | 200 updated | Verified Working · 200 |
| PATCH | 303 `/api/notifications/<int:pk>/read/` · academy/view_notifications.py:69 | Signed in | JSON · Mark read | 200 id, type, title, body, data … | Verified Working · 200, 404 |
| POST | 304 `/api/players/<int:player_id>/photo/` · academy/view_administration.py:47 | Player, coach or admin | Multipart photo | 200 id, name, age, classYear, ageTier … | Fixed and Verified · 200, 403 |
| POST | 305 `/api/admin/players/` · academy/view_administration.py:169 | Admin | JSON · Account and player | 201 user, player, temporary_password, note | Verified Working · 201, 400, 403 |
| POST | 306 `/api/admin/players/<int:player_id>/photo/` · academy/view_administration.py:47 | Player, coach or admin | Multipart photo | 200 id, name, age, classYear, ageTier … | Fixed and Verified · 200, 400, 403 |
| POST | 307 `/api/public/club-registrations/` · portal/api_views.py:30 | Public | Multipart club form and coach license | 201 status, club_id, coordinator_email, message | Verified Working · 201, 400, 409 |

### Request handling and persistence references

Backend entry points are registered in config/urls.py, accounts/urls.py, academy/urls.py and portal/api_urls.py. The table below lists direct references in each resolved handler together with the configured authentication and permission classes. Shared dispatch, generic DRF views and indirect calls are also covered by the module matrix. For a generic handler, read the named class in accounts/views.py. Pagination through academy/pagination.py preserves array responses and exposes window metadata via headers.

| API no. | View | Authentication | Permission | Direct references or configured class |
|---|---|---|---|---|
| 202 | CoordinatorGuardianCheckView | FirebaseAuthentication | IsAuthenticated | GuardianRegistrationSerializer |
| 203 | CoordinatorMemberRegistrationView | FirebaseAuthentication | IsAuthenticated | MemberRegistrationSerializer |
| 204 | CoordinatorPlayerRegistrationView | FirebaseAuthentication | IsAuthenticated | RegistrationCommandSerializer |
| 205 | MeView | FirebaseAuthentication | IsAuthenticated | UserSerializer |
| 206 | MyProfilePhotoUploadView | FirebaseAuthentication | IsAuthenticated | User.objects.select_for_update, UserSerializer |
| 207 | health | FirebaseAuthentication | AllowAny | See handler and module matrix |
| 208 | readiness | FirebaseAuthentication | AllowAny | See handler and module matrix |
| 209 | AdminUserListCreateView | FirebaseAuthentication | RoleRequired[ADMIN] | UserSerializer |
| 210 | AdminUserListCreateView | FirebaseAuthentication | RoleRequired[ADMIN] | AdminCreateUserSerializer, UserSerializer |
| 211 | AdminClubListCreateView | FirebaseAuthentication | RoleRequired[ADMIN] | AdminClubSerializer |
| 212 | AdminClubListCreateView | FirebaseAuthentication | RoleRequired[ADMIN] | AdminClubSerializer |
| 213 | AdminClubDetailView | FirebaseAuthentication | RoleRequired[ADMIN] | AdminClubSerializer |
| 214 | AdminClubDetailView | FirebaseAuthentication | RoleRequired[ADMIN] | AdminClubSerializer |
| 215 | AdminClubDetailView | FirebaseAuthentication | RoleRequired[ADMIN] | AdminClubSerializer |
| 216 | AdminCoordinatorCreateView | FirebaseAuthentication | RoleRequired[ADMIN] | AdminCoordinatorCreateSerializer, UserSerializer |
| 217 | AdminUserDetailView | FirebaseAuthentication | RoleRequired[ADMIN] | User.objects.exclude, AdminUpdateUserSerializer, UserSerializer |
| 218 | AdminGuardianLinkListCreateView | FirebaseAuthentication | RoleRequired[ADMIN] | GuardianLinkSerializer |
| 219 | AdminGuardianLinkListCreateView | FirebaseAuthentication | RoleRequired[ADMIN] | GuardianLinkSerializer |
| 220 | AdminGuardianLinkDestroyView | FirebaseAuthentication | RoleRequired[ADMIN] | GuardianLink |
| 221 | SquadListView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerSerializer |
| 222 | ClubMemberDirectoryView | FirebaseAuthentication | IsAuthenticated | User.objects.filter, GuardianLink.objects.select_related |
| 223 | CoordinatorPersonDetailView | FirebaseAuthentication | RoleRequired[COORDINATOR] | See handler and module matrix |
| 224 | CoordinatorPersonDetailView | FirebaseAuthentication | RoleRequired[COORDINATOR] | GuardianLink.objects.filter, PlayerRegistration.objects.filter, TournamentSquadEntry.objects.filter |
| 225 | MyProfileView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerSerializer |
| 226 | LinkedPlayersView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerSelectorSerializer |
| 227 | PlayerDetailView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerSerializer |
| 228 | PlayerPrivacyPinView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 229 | PlayerPrivacyPinView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 230 | PlayerPrivacyPinVerifyView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 231 | PlayerPrivacyPinResetView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 232 | PlayerAssessmentView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerDevelopmentAssessment.objects.select_related, PlayerDevelopmentAssessmentSerializer |
| 233 | PlayerAssessmentView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerProfile.objects.select_for_update, AssessmentSerializer, PlayerSerializer |
| 234 | PlayerAssessmentHistoryView | FirebaseAuthentication | IsAuthenticated | PlayerAssessmentSnapshot.objects.select_related, PlayerAssessmentSnapshotSerializer |
| 235 | PlayerStatsView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 236 | PlayerStatsView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_for_update, PlayerStatsAssessmentWriteSerializer, PlayerStatsAssessment.objects.select_for_update, PlayerStatsAssessment.objects.create, PlayerStatsAssessmentSerializer |
| 237 | PlayerMatchStatisticsView | FirebaseAuthentication | IsAuthenticated | User.objects.select_related, PlayerMatchPerformance.objects.select_related, PlayerMatchPerformanceSerializer |
| 238 | PlayerGrowthView | FirebaseAuthentication | IsAuthenticated | User.objects.select_related, PlayerAssessmentSnapshot.objects.select_related, PlayerDevelopmentAssessment.objects.select_related, PlayerStatsAssessment.objects.select_related, Attendance.objects.select_related, PlayerMatchPerformance.objects.select_related, PlayerAssessmentSnapshotSerializer, PlayerDevelopmentAssessmentSerializer, PlayerStatsAssessmentSerializer, AttendanceSerializer, PlayerMatchPerformanceSerializer |
| 239 | PlayerPositionView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerPositionSerializer, PlayerSerializer |
| 240 | EligibilityHistoryView | FirebaseAuthentication | IsAuthenticated | EligibilityHistory.objects.filter, EligibilityHistorySerializer |
| 241 | EligibilityUpdateView | FirebaseAuthentication | IsAuthenticated | PlayerSerializer |
| 242 | AgeTierSettingsView | FirebaseAuthentication | IsAuthenticated | AgeTierSettingSerializer, AgeTierSetting.objects.order_by |
| 243 | AgeTierSettingsView | FirebaseAuthentication | IsAuthenticated | AgeTierSettingSerializer, AgeTierSetting.objects.select_for_update, AgeTierSetting.objects.bulk_update |
| 244 | SquadProgressView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, Attendance.objects.filter |
| 245 | TournamentScheduleListView | FirebaseAuthentication | IsAuthenticated | TournamentSchedule.objects.all, TournamentFixture.objects.select_related, TournamentScheduleSerializer |
| 246 | TournamentScheduleListView | FirebaseAuthentication | IsAuthenticated | TournamentScheduleWriteSerializer |
| 247 | TournamentScheduleDetailView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 248 | TournamentScheduleDetailView | FirebaseAuthentication | IsAuthenticated | TournamentScheduleWriteSerializer |
| 249 | TournamentScheduleDetailView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 250 | TournamentSchedulePublishView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 251 | TournamentScheduleDocumentView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 252 | TournamentScheduleDocumentView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 253 | TournamentFixtureCreateView | FirebaseAuthentication | IsAuthenticated | TournamentFixtureWriteSerializer |
| 254 | TournamentFixtureDetailView | FirebaseAuthentication | IsAuthenticated | TournamentFixtureWriteSerializer |
| 255 | TournamentFixtureDetailView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 256 | TournamentFixtureResultView | FirebaseAuthentication | IsAuthenticated | TournamentFixtureResultWriteSerializer |
| 257 | TournamentAgeBracketCreateView | FirebaseAuthentication | IsAuthenticated | TournamentAgeBracketWriteSerializer, TournamentSchedule.objects.filter |
| 258 | TournamentAgeBracketDetailView | FirebaseAuthentication | IsAuthenticated | TournamentAgeBracketWriteSerializer, TournamentFixture.objects.select_for_update, TournamentSchedule.objects.filter |
| 259 | TournamentAgeBracketDetailView | FirebaseAuthentication | IsAuthenticated | TournamentSchedule.objects.filter |
| 260 | TournamentSquadDetailView | FirebaseAuthentication | IsAuthenticated | TournamentSquad.objects.select_related |
| 261 | TournamentSquadDetailView | FirebaseAuthentication | IsAuthenticated | TournamentSquadWriteSerializer, User.objects.filter, TournamentSquad.objects.select_for_update, TournamentSquadEntry.objects.create, TournamentSquad.objects.select_related |
| 262 | TournamentSquadCandidatesView | FirebaseAuthentication | IsAuthenticated | User.objects.filter |
| 263 | TournamentSquadPublishView | FirebaseAuthentication | IsAuthenticated | TournamentSquad.objects.select_for_update |
| 264 | FootballMatchListCreateView | FirebaseAuthentication | IsAuthenticated | FootballMatchSerializer |
| 265 | FootballMatchListCreateView | FirebaseAuthentication | IsAuthenticated | FootballMatchSerializer |
| 266 | FootballMatchDetailView | FirebaseAuthentication | IsAuthenticated | FootballMatchSerializer |
| 267 | FootballMatchDetailView | FirebaseAuthentication | IsAuthenticated | FootballMatchSerializer, PlayerMatchPerformance.objects.filter |
| 268 | MatchPerformanceListView | FirebaseAuthentication | IsAuthenticated | PlayerMatchPerformance.objects.select_related, PlayerMatchPerformanceSerializer |
| 269 | MatchRosterView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerMatchPerformance.objects.select_related, TournamentSquadEntry.objects.select_related, InjuryRecord.objects.filter, PlayerMatchPerformanceSerializer |
| 270 | MatchPerformanceDetailView | FirebaseAuthentication | IsAuthenticated | User.objects.select_related, InjuryRecord.objects.filter, InjuryRecord.objects.none, PlayerMatchPerformance.objects.select_for_update, TournamentSquad.objects.select_for_update, PlayerMatchStatisticsWriteSerializer, PlayerMatchPerformance.objects.filter, PlayerMatchPerformanceSerializer |
| 271 | MatchPerformanceDetailView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 272 | MatchPerformanceRatingView | FirebaseAuthentication | IsAuthenticated | PlayerMatchPerformance.objects.select_for_update, CoachMatchRatingSerializer, PlayerMatchPerformanceSerializer |
| 273 | MatchPerformanceRatingView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 274 | AttendanceListView | FirebaseAuthentication | IsAuthenticated | Attendance.objects.select_related, AttendanceSerializer |
| 275 | SessionAttendanceView | FirebaseAuthentication | IsAuthenticated | Attendance.objects.select_related, AttendanceSerializer |
| 276 | SessionAttendanceView | FirebaseAuthentication | IsAuthenticated | AttendanceBatchSerializer, Attendance.objects.select_related, AttendanceSerializer |
| 277 | TrainingSessionListCreateView | FirebaseAuthentication | IsAuthenticated | TrainingSessionSerializer |
| 278 | TrainingSessionListCreateView | FirebaseAuthentication | IsAuthenticated | TrainingSessionSerializer |
| 279 | TrainingSessionDetailView | FirebaseAuthentication | IsAuthenticated | TrainingSession.objects.select_for_update, TrainingSessionSerializer |
| 280 | TrainingSessionDetailView | FirebaseAuthentication | IsAuthenticated | TrainingSession.objects.select_for_update |
| 281 | SessionConfirmationView | FirebaseAuthentication | IsAuthenticated | SessionConfirmation.objects.select_related, SessionConfirmationSerializer |
| 282 | SessionConfirmationView | FirebaseAuthentication | IsAuthenticated | SessionConfirmation.objects.update_or_create, SessionConfirmationSerializer |
| 283 | DisputeListCreateView | FirebaseAuthentication | IsAuthenticated | Dispute.objects.select_related, DisputeResponse.objects.select_related, DisputeSerializer |
| 284 | DisputeListCreateView | FirebaseAuthentication | IsAuthenticated | DisputeCreateSerializer, User.objects.filter, Dispute.objects.create, DisputeSerializer |
| 285 | DisputeDetailView | FirebaseAuthentication | IsAuthenticated | Dispute.objects.select_related, DisputeSerializer |
| 286 | DisputeResponseCreateView | FirebaseAuthentication | IsAuthenticated | Dispute.objects.select_related, dispute_service.can_change_dispute_status, DisputeResponseCreateSerializer, dispute_service.append_dispute_response, DisputeSerializer |
| 287 | InjuryWorkflowListCreateView | FirebaseAuthentication | IsAuthenticated | InjuryRecordSerializer |
| 288 | InjuryWorkflowListCreateView | FirebaseAuthentication | IsAuthenticated | InjuryRecordSerializer |
| 289 | InjuryReportablePlayersView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerSelectorSerializer |
| 290 | InjuryWorkflowDetailView | FirebaseAuthentication | IsAuthenticated | InjuryRecordSerializer |
| 291 | InjuryWorkflowDetailView | FirebaseAuthentication | IsAuthenticated | InjuryRecordSerializer |
| 292 | InjuryWorkflowDetailView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 293 | InjuryAttachmentView | FirebaseAuthentication | IsAuthenticated | See handler and module matrix |
| 294 | InjuryReviewView | FirebaseAuthentication | IsAuthenticated | injury_service.review_injury, InjuryRecordSerializer |
| 295 | InjuryArchiveView | FirebaseAuthentication | IsAuthenticated | injury_service.archive_injury, InjuryRecordSerializer |
| 296 | InjuryStatusUpdateListCreateView | FirebaseAuthentication | IsAuthenticated | InjuryStatusUpdateRequestSerializer, injury_service.request_status_update |
| 297 | InjuryStatusUpdateReviewView | FirebaseAuthentication | IsAuthenticated | injury_service.review_status_update, InjuryRecordSerializer |
| 298 | DeviceRegisterView | FirebaseAuthentication | IsAuthenticated | DeviceTokenRequestSerializer, DeviceToken.objects.update_or_create |
| 299 | DeviceRegisterView | FirebaseAuthentication | IsAuthenticated | DeviceTokenRequestSerializer, DeviceToken.objects.filter |
| 300 | NotificationListView | FirebaseAuthentication | IsAuthenticated | NotificationRecord.objects.filter, NotificationRecordSerializer |
| 301 | NotificationUnreadCountView | FirebaseAuthentication | IsAuthenticated | NotificationRecord.objects.filter |
| 302 | NotificationReadAllView | FirebaseAuthentication | IsAuthenticated | NotificationRecord.objects.filter |
| 303 | NotificationReadView | FirebaseAuthentication | IsAuthenticated | NotificationRecordSerializer |
| 304 | PlayerPhotoUploadView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerProfile.objects.select_for_update, PlayerSerializer |
| 305 | AdminCreatePlayerView | FirebaseAuthentication | RoleRequired[ADMIN] | AdminCreatePlayerSerializer, UserSerializer, PlayerSerializer |
| 306 | PlayerPhotoUploadView | FirebaseAuthentication | IsAuthenticated | PlayerProfile.objects.select_related, PlayerProfile.objects.select_for_update, PlayerSerializer |
| 307 | MobileClubRegistrationView | Public | AllowAny | CoordinatorSignupForm, register_coordinator |

### Non-API URL coverage

The 20 portal and 126 administrator patterns below are outside the 76 API paths. VIEW denotes a function callback with method branching. The trace lists exercised methods, including redirects and rejections. Untraced does not imply missing functionality. This inventory includes generated Django Admin screens and framework redirects. It does not treat their mere registration as a passing test. The debug-only media pattern is listed separately. The console package is present but has no project-level include in config/urls.py.

| Route | Resolver methods | Handler or name | Django client evidence | Status |
|---|---|---|---|---|
| `/admin/` | VIEW | Framework · index | GET 200 | Verified Working |
| `/admin/login/` | VIEW | Framework · login | Registration inspected only | Partially Verified |
| `/admin/logout/` | VIEW | Framework · logout | Registration inspected only | Partially Verified |
| `/admin/password_change/` | VIEW | Framework · password_change | Registration inspected only | Partially Verified |
| `/admin/password_change/done/` | VIEW | Framework · password_change_done | Registration inspected only | Partially Verified |
| `/admin/autocomplete/` | VIEW | Framework · autocomplete | Registration inspected only | Partially Verified |
| `/admin/jsi18n/` | VIEW | Framework · jsi18n | Registration inspected only | Partially Verified |
| `/admin/r/<path:content_type_id>/<path:object_id>/` | VIEW | Framework · view_on_site | Registration inspected only | Partially Verified |
| `/admin/axes/accessattempt/` | VIEW | Framework · axes_accessattempt_changelist | Registration inspected only | Partially Verified |
| `/admin/axes/accessattempt/add/` | VIEW | Framework · axes_accessattempt_add | Registration inspected only | Partially Verified |
| `/admin/axes/accessattempt/<path:object_id>/history/` | VIEW | Framework · axes_accessattempt_history | Registration inspected only | Partially Verified |
| `/admin/axes/accessattempt/<path:object_id>/delete/` | VIEW | Framework · axes_accessattempt_delete | Registration inspected only | Partially Verified |
| `/admin/axes/accessattempt/<path:object_id>/change/` | VIEW | Framework · axes_accessattempt_change | Registration inspected only | Partially Verified |
| `/admin/axes/accessattempt/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/axes/accesslog/` | VIEW | Framework · axes_accesslog_changelist | Registration inspected only | Partially Verified |
| `/admin/axes/accesslog/add/` | VIEW | Framework · axes_accesslog_add | Registration inspected only | Partially Verified |
| `/admin/axes/accesslog/<path:object_id>/history/` | VIEW | Framework · axes_accesslog_history | Registration inspected only | Partially Verified |
| `/admin/axes/accesslog/<path:object_id>/delete/` | VIEW | Framework · axes_accesslog_delete | Registration inspected only | Partially Verified |
| `/admin/axes/accesslog/<path:object_id>/change/` | VIEW | Framework · axes_accesslog_change | Registration inspected only | Partially Verified |
| `/admin/axes/accesslog/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/axes/accessfailurelog/` | VIEW | Framework · axes_accessfailurelog_changelist | Registration inspected only | Partially Verified |
| `/admin/axes/accessfailurelog/add/` | VIEW | Framework · axes_accessfailurelog_add | Registration inspected only | Partially Verified |
| `/admin/axes/accessfailurelog/<path:object_id>/history/` | VIEW | Framework · axes_accessfailurelog_history | Registration inspected only | Partially Verified |
| `/admin/axes/accessfailurelog/<path:object_id>/delete/` | VIEW | Framework · axes_accessfailurelog_delete | Registration inspected only | Partially Verified |
| `/admin/axes/accessfailurelog/<path:object_id>/change/` | VIEW | Framework · axes_accessfailurelog_change | Registration inspected only | Partially Verified |
| `/admin/axes/accessfailurelog/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/accounts/user/<id>/password/` | VIEW | accounts/admin.py:335 | POST 302 | Partially Verified |
| `/admin/accounts/user/` | VIEW | Framework · accounts_user_changelist | Registration inspected only | Partially Verified |
| `/admin/accounts/user/add/` | VIEW | Framework · accounts_user_add | Registration inspected only | Partially Verified |
| `/admin/accounts/user/<path:object_id>/history/` | VIEW | Framework · accounts_user_history | Registration inspected only | Partially Verified |
| `/admin/accounts/user/<path:object_id>/delete/` | VIEW | Framework · accounts_user_delete | Registration inspected only | Partially Verified |
| `/admin/accounts/user/<path:object_id>/change/` | VIEW | Framework · accounts_user_change | GET 200 | Verified Working |
| `/admin/accounts/user/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/accounts/guardianlink/` | VIEW | Framework · accounts_guardianlink_changelist | Registration inspected only | Partially Verified |
| `/admin/accounts/guardianlink/add/` | VIEW | Framework · accounts_guardianlink_add | Registration inspected only | Partially Verified |
| `/admin/accounts/guardianlink/<path:object_id>/history/` | VIEW | Framework · accounts_guardianlink_history | Registration inspected only | Partially Verified |
| `/admin/accounts/guardianlink/<path:object_id>/delete/` | VIEW | Framework · accounts_guardianlink_delete | Registration inspected only | Partially Verified |
| `/admin/accounts/guardianlink/<path:object_id>/change/` | VIEW | Framework · accounts_guardianlink_change | Registration inspected only | Partially Verified |
| `/admin/accounts/guardianlink/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/accounts/club/password-check/` | VIEW | accounts/admin.py:788 | POST 200 | Verified Working |
| `/admin/accounts/club/` | VIEW | Framework · accounts_club_changelist | GET 200 | Verified Working |
| `/admin/accounts/club/add/` | VIEW | Framework · accounts_club_add | POST 200, 302, GET 200 | Verified Working |
| `/admin/accounts/club/<path:object_id>/history/` | VIEW | Framework · accounts_club_history | Registration inspected only | Partially Verified |
| `/admin/accounts/club/<path:object_id>/delete/` | VIEW | Framework · accounts_club_delete | Registration inspected only | Partially Verified |
| `/admin/accounts/club/<path:object_id>/change/` | VIEW | Framework · accounts_club_change | POST 200, 302, 403, GET 200 | Verified Working |
| `/admin/accounts/club/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/accounts/clubregistrationemailrecipient/` | VIEW | Framework · accounts_clubregistrationemailrecipient_changelist | GET 200, 403 | Verified Working |
| `/admin/accounts/clubregistrationemailrecipient/add/` | VIEW | Framework · accounts_clubregistrationemailrecipient_add | Registration inspected only | Partially Verified |
| `/admin/accounts/clubregistrationemailrecipient/<path:object_id>/history/` | VIEW | Framework · accounts_clubregistrationemailrecipient_history | Registration inspected only | Partially Verified |
| `/admin/accounts/clubregistrationemailrecipient/<path:object_id>/delete/` | VIEW | Framework · accounts_clubregistrationemailrecipient_delete | Registration inspected only | Partially Verified |
| `/admin/accounts/clubregistrationemailrecipient/<path:object_id>/change/` | VIEW | Framework · accounts_clubregistrationemailrecipient_change | Registration inspected only | Partially Verified |
| `/admin/accounts/clubregistrationemailrecipient/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/auditlog/` | VIEW | Framework · academy_auditlog_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/auditlog/add/` | VIEW | Framework · academy_auditlog_add | Registration inspected only | Partially Verified |
| `/admin/academy/auditlog/<path:object_id>/history/` | VIEW | Framework · academy_auditlog_history | Registration inspected only | Partially Verified |
| `/admin/academy/auditlog/<path:object_id>/delete/` | VIEW | Framework · academy_auditlog_delete | Registration inspected only | Partially Verified |
| `/admin/academy/auditlog/<path:object_id>/change/` | VIEW | Framework · academy_auditlog_change | Registration inspected only | Partially Verified |
| `/admin/academy/auditlog/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/notificationrecord/` | VIEW | Framework · academy_notificationrecord_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/notificationrecord/add/` | VIEW | Framework · academy_notificationrecord_add | Registration inspected only | Partially Verified |
| `/admin/academy/notificationrecord/<path:object_id>/history/` | VIEW | Framework · academy_notificationrecord_history | Registration inspected only | Partially Verified |
| `/admin/academy/notificationrecord/<path:object_id>/delete/` | VIEW | Framework · academy_notificationrecord_delete | Registration inspected only | Partially Verified |
| `/admin/academy/notificationrecord/<path:object_id>/change/` | VIEW | Framework · academy_notificationrecord_change | Registration inspected only | Partially Verified |
| `/admin/academy/notificationrecord/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/agetiersetting/` | VIEW | Framework · academy_agetiersetting_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/agetiersetting/add/` | VIEW | Framework · academy_agetiersetting_add | Registration inspected only | Partially Verified |
| `/admin/academy/agetiersetting/<path:object_id>/history/` | VIEW | Framework · academy_agetiersetting_history | Registration inspected only | Partially Verified |
| `/admin/academy/agetiersetting/<path:object_id>/delete/` | VIEW | Framework · academy_agetiersetting_delete | Registration inspected only | Partially Verified |
| `/admin/academy/agetiersetting/<path:object_id>/change/` | VIEW | Framework · academy_agetiersetting_change | Registration inspected only | Partially Verified |
| `/admin/academy/agetiersetting/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/playereligibility/` | VIEW | Framework · academy_playereligibility_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/playereligibility/add/` | VIEW | Framework · academy_playereligibility_add | Registration inspected only | Partially Verified |
| `/admin/academy/playereligibility/<path:object_id>/history/` | VIEW | Framework · academy_playereligibility_history | Registration inspected only | Partially Verified |
| `/admin/academy/playereligibility/<path:object_id>/delete/` | VIEW | Framework · academy_playereligibility_delete | Registration inspected only | Partially Verified |
| `/admin/academy/playereligibility/<path:object_id>/change/` | VIEW | Framework · academy_playereligibility_change | Registration inspected only | Partially Verified |
| `/admin/academy/playereligibility/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/eligibilityhistory/` | VIEW | Framework · academy_eligibilityhistory_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/eligibilityhistory/add/` | VIEW | Framework · academy_eligibilityhistory_add | Registration inspected only | Partially Verified |
| `/admin/academy/eligibilityhistory/<path:object_id>/history/` | VIEW | Framework · academy_eligibilityhistory_history | Registration inspected only | Partially Verified |
| `/admin/academy/eligibilityhistory/<path:object_id>/delete/` | VIEW | Framework · academy_eligibilityhistory_delete | Registration inspected only | Partially Verified |
| `/admin/academy/eligibilityhistory/<path:object_id>/change/` | VIEW | Framework · academy_eligibilityhistory_change | Registration inspected only | Partially Verified |
| `/admin/academy/eligibilityhistory/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/dispute/` | VIEW | Framework · academy_dispute_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/dispute/add/` | VIEW | Framework · academy_dispute_add | Registration inspected only | Partially Verified |
| `/admin/academy/dispute/<path:object_id>/history/` | VIEW | Framework · academy_dispute_history | Registration inspected only | Partially Verified |
| `/admin/academy/dispute/<path:object_id>/delete/` | VIEW | Framework · academy_dispute_delete | Registration inspected only | Partially Verified |
| `/admin/academy/dispute/<path:object_id>/change/` | VIEW | Framework · academy_dispute_change | Registration inspected only | Partially Verified |
| `/admin/academy/dispute/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/injuryrecord/` | VIEW | Framework · academy_injuryrecord_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/injuryrecord/add/` | VIEW | Framework · academy_injuryrecord_add | Registration inspected only | Partially Verified |
| `/admin/academy/injuryrecord/<path:object_id>/history/` | VIEW | Framework · academy_injuryrecord_history | Registration inspected only | Partially Verified |
| `/admin/academy/injuryrecord/<path:object_id>/delete/` | VIEW | Framework · academy_injuryrecord_delete | Registration inspected only | Partially Verified |
| `/admin/academy/injuryrecord/<path:object_id>/change/` | VIEW | Framework · academy_injuryrecord_change | Registration inspected only | Partially Verified |
| `/admin/academy/injuryrecord/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/injurystatusupdaterequest/` | VIEW | Framework · academy_injurystatusupdaterequest_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/injurystatusupdaterequest/add/` | VIEW | Framework · academy_injurystatusupdaterequest_add | Registration inspected only | Partially Verified |
| `/admin/academy/injurystatusupdaterequest/<path:object_id>/history/` | VIEW | Framework · academy_injurystatusupdaterequest_history | Registration inspected only | Partially Verified |
| `/admin/academy/injurystatusupdaterequest/<path:object_id>/delete/` | VIEW | Framework · academy_injurystatusupdaterequest_delete | Registration inspected only | Partially Verified |
| `/admin/academy/injurystatusupdaterequest/<path:object_id>/change/` | VIEW | Framework · academy_injurystatusupdaterequest_change | Registration inspected only | Partially Verified |
| `/admin/academy/injurystatusupdaterequest/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/footballmatch/` | VIEW | Framework · academy_footballmatch_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/footballmatch/add/` | VIEW | Framework · academy_footballmatch_add | Registration inspected only | Partially Verified |
| `/admin/academy/footballmatch/<path:object_id>/history/` | VIEW | Framework · academy_footballmatch_history | Registration inspected only | Partially Verified |
| `/admin/academy/footballmatch/<path:object_id>/delete/` | VIEW | Framework · academy_footballmatch_delete | Registration inspected only | Partially Verified |
| `/admin/academy/footballmatch/<path:object_id>/change/` | VIEW | Framework · academy_footballmatch_change | Registration inspected only | Partially Verified |
| `/admin/academy/footballmatch/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentsquad/` | VIEW | Framework · academy_tournamentsquad_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentsquad/add/` | VIEW | Framework · academy_tournamentsquad_add | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentsquad/<path:object_id>/history/` | VIEW | Framework · academy_tournamentsquad_history | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentsquad/<path:object_id>/delete/` | VIEW | Framework · academy_tournamentsquad_delete | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentsquad/<path:object_id>/change/` | VIEW | Framework · academy_tournamentsquad_change | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentsquad/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentschedule/` | VIEW | Framework · academy_tournamentschedule_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentschedule/add/` | VIEW | Framework · academy_tournamentschedule_add | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentschedule/<path:object_id>/history/` | VIEW | Framework · academy_tournamentschedule_history | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentschedule/<path:object_id>/delete/` | VIEW | Framework · academy_tournamentschedule_delete | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentschedule/<path:object_id>/change/` | VIEW | Framework · academy_tournamentschedule_change | Registration inspected only | Partially Verified |
| `/admin/academy/tournamentschedule/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/academy/playermatchperformance/` | VIEW | Framework · academy_playermatchperformance_changelist | Registration inspected only | Partially Verified |
| `/admin/academy/playermatchperformance/add/` | VIEW | Framework · academy_playermatchperformance_add | Registration inspected only | Partially Verified |
| `/admin/academy/playermatchperformance/<path:object_id>/history/` | VIEW | Framework · academy_playermatchperformance_history | Registration inspected only | Partially Verified |
| `/admin/academy/playermatchperformance/<path:object_id>/delete/` | VIEW | Framework · academy_playermatchperformance_delete | Registration inspected only | Partially Verified |
| `/admin/academy/playermatchperformance/<path:object_id>/change/` | VIEW | Framework · academy_playermatchperformance_change | Registration inspected only | Partially Verified |
| `/admin/academy/playermatchperformance/<path:object_id>/` | GET, POST, PUT, PATCH, DELETE | Framework · RedirectView | Registration inspected only | Partially Verified |
| `/admin/^(?P<app_label>axes&#124;accounts&#124;academy)/$` | VIEW | Framework · app_list | Registration inspected only | Partially Verified |
| `/admin/(?P<url>.*)$` | VIEW | Framework · catch_all_view | Registration inspected only | Partially Verified |
| `/portal/` | VIEW | portal/views.py:133 | GET 200 | Verified Working |
| `/portal/signup/` | VIEW | portal/views.py:62 | POST 200, 302, 429 | Verified Working |
| `/portal/signup/done/` | VIEW | portal/views.py:128 | GET 200 | Verified Working |
| `/portal/login/` | GET, POST, PUT | Framework · login | GET 200 | Partially Verified |
| `/portal/logout/` | POST | Framework · logout | Registration inspected only | Partially Verified |
| `/portal/password/` | GET, POST, PUT | Framework · password-change | POST 302, GET 302 | Partially Verified |
| `/portal/accounts/new/` | VIEW | portal/views.py:191 | POST 200, 302, 403, GET 200, 302 | Verified Working |
| `/portal/players/` | VIEW | portal/views.py:261 | GET 200 | Verified Working |
| `/portal/players/<int:player_id>/pin/reset/` | VIEW | portal/views.py:272 | POST 302 | Partially Verified |
| `/portal/coaches/` | VIEW | portal/views.py:294 | Registration inspected only | Partially Verified |
| `/portal/guardians/` | VIEW | portal/views.py:319 | POST 200, 302, GET 200 | Verified Working |
| `/portal/tournaments/` | VIEW | portal/view_tournaments.py:57 | POST 302, GET 403 | Partially Verified |
| `/portal/tournaments/<int:schedule_id>/` | VIEW | portal/view_tournaments.py:121 | POST 200, 302, GET 200, 404 | Verified Working |
| `/portal/tournaments/<int:schedule_id>/delete/` | VIEW | portal/view_tournaments.py:451 | Registration inspected only | Partially Verified |
| `/portal/fixtures/<int:fixture_id>/edit/` | VIEW | portal/view_tournaments.py:283 | Registration inspected only | Partially Verified |
| `/portal/fixtures/<int:fixture_id>/delete/` | VIEW | portal/view_tournaments.py:341 | Registration inspected only | Partially Verified |
| `/portal/fixtures/<int:fixture_id>/result/` | VIEW | portal/view_tournaments.py:367 | GET 200, POST 302 | Verified Working |
| `/portal/tournament-brackets/<int:bracket_id>/delete/` | VIEW | portal/view_tournaments.py:421 | Registration inspected only | Partially Verified |
| `/portal/guardians/links/<int:pk>/remove/` | VIEW | portal/views.py:357 | POST 302, 403 | Partially Verified |
| `/portal/players/<int:player_id>/photo/` | VIEW | portal/views.py:370 | POST 302, 404 | Partially Verified |
| `/^media/(?P<path>.*)$` | VIEW | Framework · serve | Registration inspected only | Partially Verified |

## 5. Database Audit

The schema scan enumerated 35 application models. The migration graph contained 51 numbered application migrations. Checks found no model drift. Fresh isolated SQLite migrations and PostgreSQL test database creation succeeded. The only migration added relative to the original main is `backend/academy/migrations/0037_injuryattachment.py`. Apply it through the normal reviewed deployment process after backup. Check the plan on staging and run `python manage.py migrate --noinput` before enabling the new application code. No production migration ran.

The table lists database relationships and explicit model constraints or indexes. Automatic field indexes and unique fields are additional to this list. Audit and score writes now share an atomic boundary. Existing club locks, registration receipts, attendance revisions, outbox claims and concurrent approval tests ran against PostgreSQL. External storage and Firebase do not participate in SQL transactions. A process interruption or a later outer transaction rollback can leave an unreferenced object. Reconcile storage references after interrupted writes.

Match history previously took four queries for one appearance and eight for five. The regression now checks flat query counts with both result lengths. An isolated injury list probe took two queries for one and eight rows. List queries defer attachment content. These are small synthetic probes, not load tests.

| Model | Relationships and deletion rule | Named constraints / indexes |
|---|---|---|
| accounts.Club | — | — |
| accounts.ClubRegistrationEmailRecipient | created_by → User (SET_NULL) | — |
| accounts.User | club → Club (PROTECT) | one_coordinator_per_club |
| accounts.PlayerRegistration | coordinator → User (PROTECT), player → User (PROTECT), guardian → User (PROTECT) | unique_player_registration_request |
| accounts.MemberRegistration | coordinator → User (PROTECT), member → User (PROTECT) | unique_member_registration_request |
| accounts.FirebaseProvisioningCleanup | — | — |
| accounts.GuardianLink | guardian → User (CASCADE), player → User (CASCADE) | — |
| academy.AgeTierSetting | — | — |
| academy.PlayerProfile | user → User (CASCADE) | — |
| academy.PlayerAssessmentSnapshot | player → User (CASCADE), assessed_by → User (SET_NULL) | academy_assess_player_date_idx |
| academy.PlayerDevelopmentAssessment | player → User (CASCADE), assessed_by → User (SET_NULL) | academy_dev_player_date_idx |
| academy.PlayerStatsAssessment | player → User (CASCADE), assessed_by → User (SET_NULL) | academy_stats_compat_idx |
| academy.PlayerPrivacyPin | player → User (CASCADE) | — |
| academy.PlayerEligibility | user → User (CASCADE) | — |
| academy.EligibilityHistory | player → User (CASCADE), changed_by → User (SET_NULL) | — |
| academy.FootballMatch | club → Club (PROTECT), created_by → User (SET_NULL) | academy_match_club_date_idx, academy_match_category_idx |
| academy.TournamentSchedule | club → Club (PROTECT), uploaded_by → User (SET_NULL) | academy_tourn_club_pub_idx |
| academy.TournamentAgeBracket | schedule → TournamentSchedule (CASCADE) | academy_unique_tournament_age_bracket, academy_tourn_bracket_idx |
| academy.TournamentSquad | bracket → TournamentAgeBracket (CASCADE), updated_by → User (SET_NULL) | — |
| academy.TournamentSquadEntry | squad → TournamentSquad (CASCADE), player → User (PROTECT), added_by → User (SET_NULL) | academy_unique_tournament_squad_player, academy_tourn_squad_player_idx |
| academy.TournamentFixture | schedule → TournamentSchedule (CASCADE), age_bracket → TournamentAgeBracket (PROTECT), completed_match → FootballMatch (SET_NULL) | academy_fixture_sched_idx |
| academy.PlayerMatchPerformance | match → FootballMatch (CASCADE), player → User (CASCADE), recorded_by → User (SET_NULL), rated_by → User (SET_NULL), squad_override_by → User (SET_NULL) | unique_player_match_performance, shots_on_target_lte_shots, goals_lte_shots_on_target, passes_completed_lte_attempted, squad_override_reason_requires_timestamp, academy_perf_player_match_idx |
| academy.DeviceToken | user → User (CASCADE) | — |
| academy.NotificationRecord | user → User (CASCADE) | notif_user_read_created_idx |
| academy.PushOutbox | — | push_outbox_due_idx |
| academy.TrainingSession | created_by → User (SET_NULL), club → Club (PROTECT) | — |
| academy.Attendance | player → User (CASCADE), session → TrainingSession (SET_NULL), recorded_by → User (SET_NULL) | attendance_scores_require_present, attendance_effort_0_100, attendance_performance_0_10, academy_att_session_status_idx, academy_att_player_date_idx |
| academy.AttendanceSubmission | coach → User (CASCADE), session → TrainingSession (CASCADE) | academy_unique_attendance_request, academy_att_submit_session_idx |
| academy.SessionConfirmation | player → User (CASCADE), session → TrainingSession (CASCADE) | — |
| academy.InjuryRecord | player → User (CASCADE), reported_by → User (SET_NULL), reviewed_by → User (SET_NULL) | academy_injury_player_date_idx |
| academy.InjuryAttachment | report → InjuryRecord (CASCADE) | — |
| academy.InjuryStatusUpdateRequest | injury → InjuryRecord (CASCADE), submitted_by → User (SET_NULL), reviewed_by → User (SET_NULL) | academy_one_pending_injury_update |
| academy.Dispute | raised_by → User (SET_NULL), subject_player → User (SET_NULL) | — |
| academy.DisputeResponse | dispute → Dispute (CASCADE), author → User (SET_NULL) | — |
| academy.AuditLog | actor → User (SET_NULL) | — |

## 6. File Upload Audit

Previous means the incoming UI branch. Both columns use 50 MB = 52,428,800 bytes per file. The application-wide limit already existed. The audit retained it. Django's DATA_UPLOAD_MAX_MEMORY_SIZE of 52 MiB limits non-file form data for standard multipart parsing. It is not an ingress limit. Django can spool larger files to temporary storage. Sanitization still reads a bounded buffer and may create decoded or rewritten copies. Budget worker memory and temporary disk for concurrent files. The 25 million pixel cap and rejection of unsupported, animated or active content remain independent of file size.

The shared image validator matrix exercised empty, 1 KiB, 1, 5, 10, 25, 49 and 50 MiB, 50 MiB plus one byte and 51 MiB. The JPEG fixtures contained valid pixels and padding. The exact-size PDF fixture moved its cross-reference table to a valid offset. Testing a validator is distinct from transmitting that size to a real bucket.

| Upload Feature | Previous Limit | Current Limit | File Types | Boundary Test | Status |
|---|---|---|---|---|---|
| Player profile and admin alias, portal roster | 50 MB | 50 MB | JPEG, PNG, WebP | Shared JPEG matrix, upload and audit rollback with simulated storage | Verified Working locally |
| Coach profile | 50 MB | 50 MB | JPEG, PNG, WebP | Same validator, coach multipart and failed audit | Verified Working locally |
| Club registration evidence on mobile and web | 50 MB | 50 MB | PDF, JPEG, PNG | Coach license field, full JPEG matrix, exact PDF and HTTP submission | Verified Working locally |
| Coach license in Django Admin and admin API | 50 MB | 50 MB | PDF, JPEG, PNG | Shared validators, exact PDF and both admin rewrite regressions | Verified Working locally |
| Tournament schedule and replacement | 50 MB | 50 MB | PDF, JPEG, PNG | Shared matrix, exact PDF, draft and document lifecycle | Verified Working locally |
| Medical certificate | 50 MB | 50 MB | PDF, JPEG, PNG | PDF multipart, authenticated download and shared parser boundary | Verified Working locally |
| Injury photograph | 50 MB | 50 MB | JPEG, PNG | Exact 50 MiB multipart JPEG, PNG retrieval, rejection and rollback | Verified Working locally |

The integrated loopback run transmitted exact 50 MiB JPEGs for coach and player photos, and exact 50 MiB PDFs for injury, tournament and public club signup. Uploaded photos used a simulated outbound storage transport. Each of the two photo, tournament and registration endpoints also rejected 50 MiB plus one byte. The injury workflow suite independently verified the one-byte-over multipart case. These results cover Django's multipart parser and validation. They do not measure the maximum accepted by a hosted proxy.

Backend controls live in config/upload_security.py, academy/storage.py, accounts/validators.py, portal/forms.py and academy/serializer_workflows.py. Flutter centralizes bytes and messages in footpath_cebu/lib/domain/entities/upload_limits.dart. The signup, tournament and injury controls and photo use cases use that limit. No second independent registration-document field was found.

The authenticated Flutter client has a two-minute transfer timeout. Storage clients allow 120 seconds. Worker timeouts are now 180 seconds in both launch configurations. Timeouts measure different stages and do not guarantee completion on slow links. No application proxy body limit was found in the repository. On staging allow the file plus multipart overhead, check the private bucket limit and test each provider path on a slow connection. Do not treat 50 MB as a maximum for the entire HTTP body.

## 7. Injury Reporting and Attachment Audit

1. A player, linked guardian, coach or coordinator submits a report. The server owns the active and pending states. JSON without a file remains supported. A multipart request accepts a single optional attachment.
2. The pending reporter or coordinator can edit report fields. Only the pending reporter can replace or remove the file. Ordinary edits preserve it. A coordinator can update a confirmed report under the workflow rules.
3. The serializer validates MIME and decoded content, rewrites supported files and saves a one-to-one InjuryAttachment in the same transaction. List results expose metadata and permissions, not binary contents. Pending withdrawal cascades. Explicit removal returns 404 on a later download. A simulated audit failure preserved the previous PNG.
4. The attachment endpoint reuses report visibility rules. A linked guardian needs an active grant where a PIN is set. The download uses a generic filename and no-store caching. The HTTP run verified denied access, successful access after PIN verification, and denial after archival even with a grant. Archived history remains available to the permitted coordinator or admin.
5. Review, recovery request, approval and archival succeeded over loopback. A recovered archived report retains its history. Deletion and archival have different retention semantics. Review operational retention and backup access before production use.

Evidence includes academy/view_injuries.py, academy/injury_service.py, academy/serializer_workflows.py, academy/test_injury_workflow.py and academy/migrations/0037_injuryattachment.py.

## 8. API Contract Compatibility

All repository paths in this table are relative to footpath_cebu/lib/data/repositories/. The comparison uses Dart request construction, DTO use and observed backend responses. AuthenticatedApiClient in ../network/authenticated_api_client.dart attaches credentials and handles JSON, binary and multipart results. Matching local tests do not establish interoperability with a live identity provider.

| Flutter Consumer | Django Endpoint | Expected Contract | Actual Contract | Resolution |
|---|---|---|---|---|
| `firebase_auth_repository.dart` | 205 · `/api/auth/me/` | Bearer profile and session restoration | Profile with role and club, 401 or retryable 503 | Preserved · local checks passed |
| `api_profile_photo_repository.dart` | 206 · `/api/auth/me/photo/` | Multipart photo and refreshed account | Profile including photo_url | Preserved · local checks passed |
| `api_club_registration_repository.dart` | 307 · `/api/public/club-registrations/` | Multipart signup with coach_license | 201 pending receipt, field errors or conflict | Preserved · local checks passed |
| `api_member_registration_repository.dart` | 203 · `/api/coordinator/member-registrations/` | Member command and replay | Member identity and coordinator reference | Preserved · local checks passed |
| `api_player_registration_repository.dart` | 202 204 · `/api/coordinator/guardians/check/` | Guardian check and requestId command | Availability, player and guardian IDs | Preserved · local checks passed |
| `api_club_member_repository.dart` | 222 · `/api/club-members/` | Role-filtered array | Club members with role fields | Preserved · local checks passed |
| `api_coordinator_people_repository.dart` | 223-224 · `/api/coordinator/people/<str:role>/<int:person_id>/` | Person detail or remove | Details and 204, conflict supported | Preserved · local checks passed |
| `api_player_repository.dart` | 221 225-227 232-234 239 304 · `/api/players/` | Profile, position, assessments and roster photo | JSON profile, selection array and assessment history | Preserved · local checks passed |
| `api_player_privacy_pin_repository.dart` | 228-231 · `/api/players/<int:player_id>/pin/` | Status, verification and reset | PIN status, unlockToken, lockout response | Preserved · local checks passed |
| `api_age_tier_repository.dart` | 242-243 · `/api/age-tiers/` | Age band array | tier, minAge, maxAge array | Preserved · local checks passed |
| `api_eligibility_history_repository.dart` | 240-241 · `/api/players/<int:player_id>/eligibility-history/` | School applicability and eligibility edits | applicable, results and updated profile | Preserved · local checks passed |
| `api_player_stats_repository.dart` | 235-236 · `/api/players/<int:player_id>/stats/` | Catalog and integer score map | Comparison, history and assessment | Preserved · local checks passed |
| `api_growth_repository.dart` | 238 · `/api/players/<int:player_id>/growth/` | Date-filtered growth | Player, filter and history sections | Preserved · local checks passed |
| `api_progress_repository.dart` | 244 · `/api/progress/squad/` | Scoped squad summary array | Array with player progress | Preserved · local checks passed |
| `api_tournament_schedule_repository.dart` | 245-259 · `/api/tournament-schedules/` | Schedule, bracket, fixture, result and document | Schedule JSON, list, deletion or conflict | Preserved · local checks passed |
| `api_tournament_roster_repository.dart` | 260-263 · `/api/tournament-brackets/<int:bracket_id>/squad/` | Candidate list, entries and publication | Entries, state, availability by role | Preserved · local checks passed |
| `api_match_repository.dart` | 237 264-273 · `/api/players/<int:player_id>/match-statistics/` | Match events, ratings, player history | Match, performances, range and summary | Preserved · local checks passed |
| `api_attendance_repository.dart` | 274-276 · `/api/attendance/` | Batch records and replay headers | Array with revision headers and conflict handling | Preserved · local checks passed |
| `api_training_repository.dart` | 277-280 · `/api/training-sessions/` | Period and scheduled session fields | Array, session, cancellation and conflict | Preserved · local checks passed |
| `api_session_confirmation_repository.dart` | 281-282 · `/api/session-confirmations/` | Player history and response | sessionId, playerId, status and respondedAt | Preserved · local checks passed |
| `api_dispute_repository.dart` | 283-286 · `/api/disputes/` | Open, retrieve and respond | Scoped thread, response and status | Preserved · local checks passed |
| `api_injury_repository.dart` | 287-297 · `/api/injuries/` | JSON or multipart, download private bytes | Attachment metadata, binary response, state and permissions | Preserved · local checks passed |
| `api_device_repository.dart` | 298-299 · `/api/devices/` | Register or unregister token | 204 empty | Preserved · local checks passed |
| `api_notification_repository.dart` | 300-303 · `/api/notifications/` | Inbox, unread count and read actions | Array, count, updated count and owned item | Preserved · local checks passed |

Inventory ranges identify related route families. Admin-only operations, alias routes and probes need no separate Flutter repository. Section 4 is authoritative for method coverage. The Flutter code was not edited on the audit branch.

## 9. Automated Testing Results

| Test Category | Total | Passed | Failed | Skipped | Notes |
|---|---|---|---|---|---|
| UI baseline Django | 539 | 530 | 0 | 9 | 8 PostgreSQL cases and optional browser test skipped |
| Backend Django on SQLite | 559 | 551 | 0 | 8 | Admin browser enabled, PostgreSQL cases skipped |
| Backend Django on PostgreSQL | 559 | 559 | 0 | 0 | PostgreSQL 17, real headless Chrome admin flow |
| Integrated Django on SQLite | 559 | 551 | 0 | 8 | Same eight database-specific skips |
| Integrated Django on PostgreSQL | 559 | 559 | 0 | 0 | Includes concurrency and admin browser |
| ui Flutter | 491 | 491 | 0 | 0 | VM suite, expanded reporter |
| be Flutter | 491 | 491 | 0 | 0 | VM suite, expanded reporter |
| integration Flutter | 491 | 491 | 0 | 0 | VM suite, expanded reporter |
| Integrated loopback requests | 55 | 55 | 0 | 0 | Includes expected 400, 401, 403, 405 and 415 responses |
| IndexedDB fallback | 1 | 1 | 0 | 0 | Standalone JavaScript build of same Dart enqueue, close and reopen logic. All three assertions passed in Chrome |
| Optional Flutter browser runner | 1 | 0 | 0 | 1 | Stopped during suite loading. No result from the runner, see section 12 |

Counts overlap between branches, engines and targeted checks. No totals are summed across reruns. The official UI baseline was rerun without instrumentation after an initial trace failed to format a validation response with integer keys. The corrected tracer stores route, status and field names only. The optional Chrome runner stop is counted as unexecuted, not a test assertion result.

Reproduction used the backend virtual environment and an isolated settings overlay with temporary databases, local media, no production environment file and in-memory mail. Django checks comprised manage.py check, makemigrations --check --dry-run, showmigrations, migrate --plan, migrate --noinput and test --noinput. The SQLite route trace invoked Django's test command through execute_from_command_line. PostgreSQL used the standard manage.py command, disposable loopback credentials and a separate test database. The deployment check used synthetic non-debug settings and passed with --fail-level WARNING. pip check passed. Ruff check and format --check passed on the audit and integration trees. UI baseline lint passed, with five existing formatting diagnostics in academy/view_people.py, accounts/admin.py, accounts/context_processors.py, accounts/test_club_registration_notifications.py and portal/registration_notifications.py. The audit branch resolved those diagnostics.

Flutter pub get --enforce-lockfile passed on the UI branch. The same dependency tree served all three checkouts. Each ran flutter analyze --no-pub, flutter test --no-pub --concurrency=4 -r expanded and flutter build apk --debug --no-pub. Debug APK success is separate from release signing. No real email, push, production bucket or Firebase operations were attempted.

The loopback WSGI run used a copy of the freshly migrated SQLite database and a real HTTP client. Authentication verification, identity provisioning and provider enablement were simulated. The run covered liveness, readiness, missing login, four active roles, club signup and pending access, coordinator approval via Django admin test client, restored access, existing-guardian player creation, profile and position updates, training creation, replayed roll call, one attendance history entry, injury reporting, certificate retrieval, review, recovery, PIN privacy, archival, matches and statistics, schedule, bracket, squad and fixture result, and inbox readback. The synthetic clock scenario moved the training date to the present to allow same-day roll call. Inbox seeding used a synthetic row. Unsupported methods returned 405 and a text body on an injury submission returned 415. Application limits returned 400 for excess file bytes. No live gateway was used to reproduce 413, 502 or 504. Unexpected 500 responses were not observed in the final run. Earlier mock upload configuration used an unsupported placeholder key and returned 400. A correctly shaped synthetic placeholder with mocked transport exercised the storage path. No live device delivery was inferred.

## 10. Branch Verification Results

Original main and origin/main at synchronization were both `7a262aa57c0fd3d02ed960e2e012a83c131bc21b`. The UI branch was preserved. Sequential clean checkouts allowed use of the same configured Android SDK. The feature branches were checked independently. Integration used two explicit merge commits in UI-first order. Both ancestry checks and a full tree equality comparison against the backend tip passed. The combined change contained 168 paths before this report, with no deletions, conflict markers or whitespace errors in the inspected diff.

| Branch | Tested Commit | Django Tests | Flutter Tests | Analyzer | APK Build | Status |
|---|---|---|---|---|---|---|
| feature/app-wide-ui-ux-redesign | `48ee32b9f11e7c36cae8bc01686b287f23f05924` | 530 passed, 9 skipped | 491 passed | Clean | Debug passed | Required baseline passed |
| feature/backend-full-scale-audit | `2105597edb3789e8f1470ce47941408acf1a3437` | 551 + 8 skipped on SQLite, 559 passed on PostgreSQL | 491 passed | Clean | Debug passed | Passed |
| integration/ui-backend-verification | `81da582e0bdad94436a6e7c3b2b90d3e509222ef` | 551 + 8 skipped on SQLite, 559 passed on PostgreSQL | 491 passed | Clean | Debug passed | Combined source passed |
| main after integration | Target is the report-only child of `81da582e0bdad94436a6e7c3b2b90d3e509222ef` | Same tested application tree | Same tested application tree | Same code | Same build inputs | Post-fast-forward result recorded separately |

This report precedes the authorized fast-forward. Its own hash and the post-fast-forward checks cannot be attested by the commit that creates it. Compare git rev-parse main and git rev-parse integration/ui-backend-verification at handoff. The final execution record supplies those results without changing the verified history.

## 11. Git Commit History

| Activity ID | Commit Hash | Commit Message | Files Changed | Tests Performed |
|---|---|---|---|---|
| A01 | `65aacbc574f48d2662ff461abf9c1ee727929303` | fix(api): validate record IDs, history dates and object payloads before lookups | `backend/academy/_view_support.py`<br>`backend/academy/growth.py`<br>`backend/academy/request_validation.py`<br>`backend/academy/test_request_validation.py`<br>`backend/academy/view_disputes.py`<br>`backend/academy/view_injuries.py`<br>`backend/academy/view_match_analysis.py`<br>`backend/academy/view_matches.py`<br>`backend/academy/view_players.py`<br>`backend/academy/view_training.py` | 204 request, match, growth and workflow tests |
| A02 | `9215e58782615a2dfd60861a93c0e4cba9b64004` | fix(auth): distinguish Firebase outages from expired or disabled identities | `backend/accounts/authentication.py`<br>`backend/accounts/test_auth_availability.py` | 20 auth and access tests |
| A03 | `82d0b73730b7885fadc0e3be8dc1a39501d27da0` | fix(api): return a retryable response when database connections fail | `backend/accounts/test_api_availability.py`<br>`backend/config/api_errors.py` | 5 error mapping and architecture tests |
| A04 | `1078b6c488dc57d9ce81513c7b49c786eff8b445` | fix(matches): atomically save results and enforce recorded scoring totals | `backend/academy/_view_support.py`<br>`backend/academy/test_match_statistics.py`<br>`backend/academy/view_matches.py` | 54 match, tournament and injury tests |
| A05 | `92d1584d1a078cc6949990c4b72e81f9602d6712` | perf(matches): load fixture age brackets with match history and rosters | `backend/academy/test_match_statistics.py`<br>`backend/academy/view_match_analysis.py`<br>`backend/academy/view_matches.py` | 44 match and growth tests |
| A06 | `9f7483813c8169b39a8c18d33924551cea6b793b` | fix(storage): preserve active photos and schedule documents until replacement commits | `backend/academy/storage.py`<br>`backend/academy/test_notifications_and_photo.py`<br>`backend/academy/test_tournament_schedules.py`<br>`backend/academy/view_administration.py`<br>`backend/academy/view_tournaments.py`<br>`backend/accounts/test_profile_photo.py`<br>`backend/accounts/views.py`<br>`backend/portal/view_tournaments.py`<br>`backend/portal/views.py` | 192 storage, tournament, portal and related tests |
| A07 | `946706a3e638994be94d4e1c7deda53a2bfb0fa5` | fix(uploads): return field errors for oversized image dimensions | `backend/academy/test_injury_workflow.py`<br>`backend/config/upload_security.py` | 43 injury, photo and account tests |
| A08 | `4711f8bcb927579838d3cbd9a9eba2ccba1a5f4c` | fix(accounts): persist sanitized coach licenses from both admin surfaces | `backend/accounts/admin.py`<br>`backend/accounts/serializers.py`<br>`backend/accounts/test_admin_uploads.py` | 73 admin and portal cases, two initial skips covered in PostgreSQL |
| A09 | `f95d80b5686d6032484978dfb8e404c3dd72ab8d` | test(api): exercise admin, player, dispute and tournament round trips | `backend/academy/test_api_roundtrips.py`<br>`backend/academy/test_tournament_schedules.py` | 3 API round trips |
| A10 | `19bffb0182ed46ec80c3eb799f89fe8cad8be313` | test(uploads): verify real photo and PDF payloads at the 50 MB boundary | `backend/accounts/test_upload_boundaries.py` | 3 size matrix tests |
| A11 | `ff2abfa77953005acad69171437aff01a47d22e0` | fix(backend): allow Gunicorn workers to finish storage requests within the upload budget | `backend/Dockerfile`<br>`compose.production.yml` | Both worker commands checked against storage timeout |
| A12 | `2105597edb3789e8f1470ce47941408acf1a3437` | style(backend): align existing account and registration modules with Ruff formatting | `backend/accounts/context_processors.py`<br>`backend/accounts/test_club_registration_notifications.py`<br>`backend/portal/registration_notifications.py` | Ruff format and full branch tests |
| A13 | `8cc825df545e7245130b6e4b8f18eefada321347` | merge: integrate application-wide UI and UX redesign | 138 paths against first parent. `git diff --name-only 8cc825df54^1 8cc825df54` | Tree equals preserved UI tip |
| A14 | `81da582e0bdad94436a6e7c3b2b90d3e509222ef` | merge: integrate backend reliability and API corrections | 36 paths against first parent. `git diff --name-only 81da582e0b^1 81da582e0b` | Tree equals backend tip, full combined tests |
| A15 | This report commit | docs(backend): document full-scale backend audit and integration results | docs/BACKEND-FULL-SCALE-AUDIT.md | Scope and whitespace verification |

Development commit subjects identify activities only. Findings are based on source, reproduced behavior and tests. Original UI commits remain reachable through the first merge.

## 12. Remaining Issues

| Description and feature | File | Evidence and cause | Action and owner | Priority | Release impact |
|---|---|---|---|---|---|
| External authentication and approval | backend/accounts/authentication.py, backend/accounts/services.py, backend/accounts/admin.py | Tests use synthetic provider outcomes. No authorized live credentials used. | Identity team should validate issuance, refresh, revocation, provisioning, approval and compensation in staging. | High | Required before live sign-in rollout |
| Private object storage and cleanup | backend/academy/storage.py, backend/accounts/storage.py | HTTP transport simulated and local fallback exercised. Cloud policies, interrupted writes and retries depend on the provider. | Storage operations should verify private bucket access, signed expiry, 50 MB transfers, stale object reconciliation and cleanup. | High | Required before real uploads |
| Delivery and retries | backend/portal/registration_notifications.py, backend/academy/notifications.py, backend/academy/management/commands/deliver_notifications.py | Simulated mail and push failures, no real recipient. | Operations should run controlled sandbox SMTP, FCM and worker checks, including retry and deduplication. | High | Delivery remains unverified |
| Hosting, resource use and migrations | compose.production.yml, backend/Dockerfile, backend/config/settings.py, backend/academy/migrations/0037_injuryattachment.py | Synthetic databases only. No Docker CLI, live proxy, shared production cache, real backups or concurrent 50 MB load run. | Platform team should validate image, TLS, allowed origins, proxy size, Redis, memory, temporary disk, migration plan and restore. | High | Deployment gate |
| Flutter web runner stalls at loading | footpath_cebu/test/data/web_attendance_outbox_browser_test.dart | Chrome, Edge and Wasm attempts stopped before assertions. Underlying cause unconfirmed. Equivalent Dart storage path passed in headless Chrome. | Frontend CI should rerun the original browser command on its supported host and check browser runner initialization. | Medium | No local API failure observed. Browser CI remains open |
| Physical-device behavior and plugin warnings | footpath_cebu/pubspec.yaml, footpath_cebu/lib/data/network/authenticated_api_client.dart | Debug build warns about future Kotlin plugin requirements for Firebase dependencies. No real camera, file picker, slow mobile transfer or signed release tested. | Mobile team should validate real devices, background retry, file selection, certificate viewing and release configuration. Track plugin migration. | Medium | Required before device release |
| Portal and generated admin screens | backend/config/urls.py, backend/portal/urls.py, backend/accounts/admin.py, backend/academy/admin.py | Section 4 marks registrations lacking success traces. No assertion of exhaustive browser coverage. | Web QA should cover remaining staff actions, rendered forms and redirects with role-specific fixtures. | Medium | Limits browser coverage |
| Scout reporting | backend/accounts/models.py, backend/academy/urls.py, backend/academy/models.py | No dedicated scout role or API found. No existing contract established. | Product owner should confirm scope before assigning implementation. | Scope decision | No existing feature removed |

## 13. Final Readiness Assessment

Local backend and API verification passed on the combined source tree. Schema checks and PostgreSQL concurrency tests support the tested data integrity claims. Role, PIN and authentication error cases passed against isolated identities. Shared upload boundaries, private downloads and rollback behavior passed in local tests. Flutter source was preserved, the analyzer was clean, the VM suite passed and the Android debug application compiled.

This supports local integration. Production release remains conditional on the staging checks in section 12 and the injury attachment migration. No claim is made that all possible server errors, network interruptions or device-specific failures have been eliminated. No remote push or deployment was performed.

### Source inventory

Tracked backend files scanned by the audit, grouped by directory. The presence of a file here describes source coverage. Runtime test evidence is listed separately.

| Directory | Count | Files |
|---|---|---|
| backend | 11 | `.dockerignore`, `.env.example`, `.gitignore`, `Dockerfile`, `manage.py`, `package.json`, `pyproject.toml`, `requirements.lock`, `requirements.txt`, `tailwind.config.js`, `test_uploads.py` |
| backend/academy | 73 | `__init__.py`, `_view_support.py`, `admin.py`, `apps.py`, `assessment_framework.py`, `attendance_service.py`, `dispute_service.py`, `eligibility_service.py`, `errors.py`, `growth.py`, `injury_service.py`, `match_statistics.py`, `model_match_performance.py`, `model_notifications.py`, `model_operations.py`, `model_players.py`, `model_tournaments.py`, `model_training.py`, `models.py`, `notifications.py`, `pagination.py`, `pin_service.py`, `player_stats.py`, `player_unlock.py`, `push_delivery.py`, `request_validation.py`, `schedule_conflicts.py`, `serializer_match_performance.py`, `serializer_notifications.py`, `serializer_players.py`, `serializer_tournaments.py`, `serializer_training.py`, `serializer_workflows.py`, `serializers.py`, `signals.py`, `storage.py`, `test_api_roundtrips.py`, `test_architecture.py`, `test_backend_audit.py`, `test_coordinator_people.py`, `test_development_assessment.py`, `test_injury_migration.py`, `test_injury_workflow.py`, `test_integrity_fixes.py`, `test_match_statistics.py`, `test_notifications_and_photo.py`, `test_player_growth.py`, `test_player_stats.py`, `test_postgres_concurrency.py`, `test_request_validation.py`, `test_seeded_command.py`, `test_tournament_match_enforcement.py`, `test_tournament_rosters.py`, `test_tournament_schedules.py`, `test_tournament_training_conflicts.py`, `tests.py`, `tournament_publication.py`, `tournament_results.py`, `tournament_rosters.py`, `transactions.py`, `urls.py`, `view_administration.py`, `view_disputes.py`, `view_injuries.py`, `view_match_analysis.py`, `view_matches.py`, `view_notifications.py`, `view_people.py`, `view_players.py`, `view_tournament_brackets.py`, `view_tournaments.py`, `view_training.py`, `views.py` |
| backend/academy/management | 1 | `__init__.py` |
| backend/academy/management/commands | 5 | `__init__.py`, `deliver_notifications.py`, `seed_academy.py`, `seeded.py`, `verify_audit_log.py` |
| backend/academy/migrations | 39 | `0001_initial.py`, `0002_attendance_effort_attendance_note_and_more.py`, `0003_injuryrecord.py`, `0004_dispute_disputeresponse.py`, `0005_playereligibility_playerprofile_date_of_birth_and_more.py`, `0006_sessionconfirmation.py`, `0007_eligibilityhistory.py`, `0008_playerprofile_coach_notes.py`, `0009_trainingsession_club.py`, `0010_agetiersetting_playerprofile_diving_and_more.py`, `0011_auditlog.py`, `0012_playerprivacypin.py`, `0013_playerunlock_indexes.py`, `0014_notificationrecord.py`, `0015_alter_trainingsession_club_protect.py`, `0016_footballmatch_playermatchperformance_and_more.py`, `0017_tournament_schedule_and_fixture.py`, `0018_split_match_statistics_and_ratings.py`, `0019_injury_confirmation_workflow.py`, `0020_tournament_dates_and_age_brackets.py`, `0021_tournament_squads.py`, `0022_tournament_match_roster_enforcement.py`, `0023_player_growth.py`, `0024_player_development_assessment.py`, `0025_tournament_venue_and_u21_limit.py`, `0026_tournament_draft_default.py`, `0027_tournament_tiers_and_training_conflicts.py`, `0028_player_stats_and_training_details.py`, `0029_player_stats_validators_and_focus_choices.py`, `0030_auditlog_entry_hash_auditlog_previous_hash_and_more.py`, `0031_audit_sequence.py`, `0032_pushoutbox.py`, `0033_attendance_idempotency.py`, `0034_alter_trainingsession_date.py`, `0035_injury_type_and_severity.py`, `0035_purge_coordinator_deleted_players.py`, `0036_merge_injury_and_player_purge.py`, `0037_injuryattachment.py`, `__init__.py` |
| backend/accounts | 38 | `__init__.py`, `admin.py`, `apps.py`, `authentication.py`, `context_processors.py`, `fields.py`, `firebase.py`, `guardian_access.py`, `models.py`, `permissions.py`, `registration_serializers.py`, `registration_service.py`, `serializers.py`, `services.py`, `storage.py`, `test_admin_uploads.py`, `test_api_availability.py`, `test_auth_availability.py`, `test_club_application_review.py`, `test_club_deletion.py`, `test_club_hierarchy.py`, `test_club_registration_notifications.py`, `test_coach_license_validation.py`, `test_coordinator_access_lifecycle.py`, `test_member_registration.py`, `test_player_registration.py`, `test_profile_photo.py`, `test_provisioning.py`, `test_readiness.py`, `test_security_controls.py`, `test_storage.py`, `test_upload_boundaries.py`, `tests.py`, `throttling.py`, `urls.py`, `validators.py`, `view_registration.py`, `views.py` |
| backend/accounts/browser_tests | 1 | `club_review.cjs` |
| backend/accounts/management | 1 | `__init__.py` |
| backend/accounts/management/commands | 3 | `__init__.py`, `retry_provisioning_cleanup.py`, `seed_users.py` |
| backend/accounts/migrations | 14 | `0001_initial.py`, `0002_guardianlink.py`, `0003_club_alter_user_role_user_club.py`, `0004_club_coach_license_club_cvfa_membership_and_more.py`, `0005_user_one_coordinator_per_club_and_role_label.py`, `0006_alter_user_club_protect.py`, `0007_alter_club_coach_license.py`, `0008_user_profile_photo_path.py`, `0009_alter_club_coach_license.py`, `0010_coordinator_player_registration.py`, `0011_user_middle_initial.py`, `0012_alter_user_role.py`, `0013_club_registration_email_recipient.py`, `__init__.py` |
| backend/accounts/static/footpath | 3 | `admin.css`, `admin.js`, `club_review.js` |
| backend/accounts/templates/accounts/admin | 1 | `index.html` |
| backend/accounts/templates/admin/accounts/club | 2 | `change_form.html`, `review_confirmation.html` |
| backend/assets | 1 | `portal.css` |
| backend/config | 8 | `__init__.py`, `api_errors.py`, `application_errors.py`, `asgi.py`, `settings.py`, `upload_security.py`, `urls.py`, `wsgi.py` |
| backend/console | 5 | `__init__.py`, `apps.py`, `tests.py`, `urls.py`, `views.py` |
| backend/console/static/console | 2 | `app.js`, `console.css` |
| backend/console/templates/console | 1 | `index.html` |
| backend/portal | 15 | `__init__.py`, `api_urls.py`, `api_views.py`, `apps.py`, `decorators.py`, `forms.py`, `middleware.py`, `ratelimit.py`, `registration_notifications.py`, `services.py`, `test_mobile_registration_api.py`, `tests.py`, `urls.py`, `view_tournaments.py`, `views.py` |
| backend/portal/static/portal | 2 | `portal.css`, `portal.js` |
| backend/portal/templates/portal | 18 | `_create_form.html`, `_icon.html`, `_tournament_state.html`, `base.html`, `coaches.html`, `create_account.html`, `dashboard.html`, `guardians.html`, `login.html`, `password_change.html`, `players.html`, `public_base.html`, `signup.html`, `signup_done.html`, `tournament_fixture_form.html`, `tournament_fixture_result.html`, `tournament_schedule_detail.html`, `tournament_schedules.html` |
| backend/scripts | 2 | `postgres_backup.py`, `postgres_restore.py` |
