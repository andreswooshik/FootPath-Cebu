# FootPath Cebu Backend - Capstone Preparation Guide

A plain-language study guide to the server side of FootPath Cebu. Every technical term is explained the first time it appears, and every key feature is described in three steps: what it is, how it works, and why it matters for the defense.

## How to use this guide

Read Section 1 and Section 2 first. They give you the mental model and the vocabulary. Then read Section 3 to understand one request from start to finish. Sections 4 to 8 explain the features you are most likely to be asked about. Section 9 is the security story, Section 10 covers testing, Section 11 is a question-and-answer drill, and Section 12 is a short demo walkthrough.

If you only have ten minutes before the defense, read "The backend in one page", the glossary, and the seven answers in Section 11.

> Accuracy note: every claim here comes from the code in `backend/`. File names are included so you can point at the exact source when a panelist asks "where is that?"

---

## 1. The backend in one page

The backend is a **Django** application. Django is a Python web framework: a toolkit for receiving HTTP requests, applying rules, reading and writing a database, and returning responses.

The backend has four jobs:

1. **Prove who is calling.** The mobile app signs users in with **Firebase** (a Google identity service). Every request carries a Firebase **ID token**. The backend verifies that token with the Firebase Admin SDK.
2. **Decide what that person may see or do.** The backend looks up its own local user record, reads the user's **role** (ADMIN, COORDINATOR, COACH, PLAYER, GUARDIAN) and **club**, then applies role checks and club checks. The token proves identity; it does not grant permissions by itself.
3. **Enforce the football rules.** Attendance can only be recorded by a coach for their own club. Eligibility only exists for school-affiliated clubs. Injuries need coordinator review. Tournament schedules can only be published when they are internally consistent.
4. **Store data safely.** Data lives in a relational database through Django's **ORM** (Object-Relational Mapper - Python classes that read and write database tables). Money and medical data are not involved, but household, medical (injury), and academic-eligibility data are, so the backend adds ownership checks, audit trails, and privacy controls.

Three client surfaces talk to it:

- The **Flutter mobile app** uses JSON over HTTP with a Firebase Bearer token under `/api/`.
- The **web portal** for coordinators uses normal Django **sessions** (a cookie remembers the login) under `/portal/`.
- The **Django admin** for super admins uses sessions under `/admin/`.

The backend is the only component that holds secrets (Firebase service account, database password, Supabase service key). The Flutter app never talks to the database or to Supabase directly.

```text
Flutter app  --Bearer ID token-->  /api/   (Django REST Framework)
Web browser  --session cookie---->  /portal/ and /admin/  (Django views/admin)
                                         |
                                         v
                             Django views -> serializers/forms
                                         |
                             services and model rules
                                         |
                    Django ORM -> SQLite (dev/test) or PostgreSQL (prod)
                                         |
                     Firebase Admin (verify login, send push)
                     Supabase Storage (private photos and documents)
                     Redis (shared cache in production)
```

---

## 2. Technical vocabulary for beginners

Each term has a plain-English meaning first, then how it appears in this repository. You do not need to memorize the technical column; you need to be able to say the plain column confidently and point to the right file.

### 2.1 Web and API basics

| Term | Plain-English meaning | How it is used here |
|---|---|---|
| Backend / server | The program that runs on a computer somewhere else and answers requests | This Django project in `backend/` |
| Client | The program the user touches that asks the backend for data | The Flutter app and the web browser |
| HTTP | The language browsers and apps use to ask for things over the internet | Every request has a method such as GET, POST, PATCH, DELETE |
| Endpoint / route | One address the server listens on, such as `/api/players/` | Defined in `accounts/urls.py`, `academy/urls.py`, `portal/urls.py` |
| API | A contract that lets one program use another program's features | The JSON endpoints under `/api/` |
| REST | A style of API that treats data as resources and uses HTTP methods | GET reads, POST creates, PATCH updates, DELETE removes |
| JSON | A text format for structured data, like `{"id": 7, "name": "Ana"}` | Request and response bodies for the mobile API |
| Request / response | The question the client sends and the answer the server sends | DRF receives a `Request` and returns a `Response` |
| Status code | A number that summarizes the result | 200 OK, 201 Created, 400 Bad Request, 401 Unauthorized, 403 Forbidden, 404 Not Found, 409 Conflict, 429 Too Many Requests |
| Payload | The actual data inside a request or response | The JSON body of a POST request |
| Header | Extra information attached to a request, separate from the body | `Authorization: Bearer ...`, `If-Match`, `X-Player-Unlock` |
| Query parameter | A value in the URL after `?`, used to filter or page data | `?range=last10&category=training` |
| Multipart form | A request format that can carry files plus text fields | Photo uploads and club-license uploads |
| Base URL | The root address of the API | Configured in the Flutter app, for example `http://10.0.2.2:8000` for the Android emulator |
| CORS | A browser security rule about which websites may call the API | Configured with `django-cors-headers`; wildcard in development, explicit list in production |

### 2.2 Django and DRF basics

| Term | Plain-English meaning | How it is used here |
|---|---|---|
| Django | A Python web framework that provides routing, database access, sessions, admin, forms, and security tools | The whole backend |
| App | A folder inside a Django project that groups related code | `accounts`, `academy`, `portal`, `console`, `config` |
| `config` | The project settings package, not a feature app | `config/settings.py`, `config/urls.py`, error translation, upload security |
| Model | A Python class that describes one database table | `User`, `Club`, `PlayerProfile`, `TrainingSession`, `Attendance` |
| ORM | Object-Relational Mapper; lets you write Python instead of SQL | `PlayerProfile.objects.filter(...)`, `select_related(...)` |
| Migration | A versioned Python file that changes the database schema | 37 in `academy/migrations/` and 13 in `accounts/migrations/` |
| QuerySet | A lazy database query you can filter, order, and limit | `User.objects.filter(club_id=..., role=Roles.PLAYER)` |
| View | The function or class that handles one endpoint | `academy/view_players.py`, `academy/view_training.py` |
| Function-based view | A view written as a plain function | `health` and `readiness` in `accounts/views.py` |
| Class-based view | A view written as a class, often using DRF's `APIView` or generics | Most endpoints |
| Serializer | A class that validates incoming JSON and shapes outgoing JSON | `academy/serializer_players.py`, `accounts/serializers.py` |
| Form | Django's HTML-form validator, used by the portal | `portal/forms.py` |
| Middleware | Code that runs on every request before or after a view | Security headers, sessions, CORS, CSRF, Axes |
| Signal | A hook that fires automatically when a model is saved or deleted | `academy/signals.py` writes eligibility history |
| `select_related` | A query optimization that joins related rows in one query | Used to avoid one query per user or club |
| `select_for_update` | A database row lock that stops two requests from changing the same row at once | Used in attendance, registration, and tournament publishing |
| Transaction | A group of database changes that either all succeed or all fail | `transaction.atomic()` |
| Management command | A Python script run through `manage.py` | `seed_academy`, `verify_audit_log`, `deliver_notifications` |
| Fixture / test factory | Reusable setup data for automated tests | Helper functions at the top of test files |

### 2.3 Django REST Framework (DRF) basics

| Term | Plain-English meaning | How it is used here |
|---|---|---|
| DRF | A toolkit on top of Django for building JSON APIs | Installed as `rest_framework` |
| Authentication class | The code that turns a request into a user | `accounts/authentication.py::FirebaseAuthentication` |
| Permission class | The code that decides whether that user is allowed | `accounts/permissions.py::role_required`, `IsAuthenticated` |
| Throttle | A rate limit, so one client cannot flood the server | Defaults in `REST_FRAMEWORK` settings |
| Pagination | Returning a limited page of results instead of everything | `LimitOffsetPagination` on admin lists |
| Exception handler | Central code that converts errors into JSON responses | `config/api_errors.py` |
| `APIView` | A basic DRF view class you write methods on (`get`, `post`) | Most feature views |
| `force_authenticate` | A test helper that skips real login | Used throughout the test suite |

### 2.4 Identity and security terms

| Term | Plain-English meaning | How it is used here |
|---|---|---|
| Identity provider | A trusted service that confirms who a person is | Firebase Authentication |
| ID token | A signed, short-lived proof of login issued by the identity provider | Sent as `Authorization: Bearer <token>` |
| JWT | JSON Web Token; a signed token format | Firebase ID tokens are JWTs, but the backend lets Firebase verify them instead of trusting claims itself |
| Authentication | Proving who you are | Firebase token verification; Django session login for the portal |
| Authorization | Deciding what you may do | Role, club, ownership, guardian-link, and PIN checks |
| RBAC | Role-Based Access Control; permissions follow the role | `Roles.ADMIN`, `COORDINATOR`, `COACH`, `PLAYER`, `GUARDIAN` |
| Multi-tenancy | Many organizations share one system but cannot see each other's data | Each `User` and most domain rows belong to one `Club` |
| Tenant | One isolated organization in a multi-tenant system | A `Club` |
| Object-level authorization | Checking ownership of the specific record, not just the endpoint | "Is this player in my club?" checks |
| Hashing | One-way scrambling of a secret so the original cannot be recovered | Passwords and privacy PINs use Argon2 |
| Salt | Random data added before hashing so identical secrets produce different hashes | Django's password hasher handles this |
| Encryption | Reversible scrambling using a key | Not used for these fields; HTTPS protects data in transit |
| HTTPS / TLS | Encrypted HTTP | Terminated by a proxy in production; Django redirects and sets secure cookies |
| CSRF | Cross-Site Request Forgery; a trick that makes a logged-in browser submit a harmful request | Django's CSRF middleware protects the session-based portal |
| XSS | Cross-Site Scripting; injecting scripts into pages | Templates escape output; a Content-Security-Policy header is added for the portal |
| Brute force | Repeatedly guessing a password | Django Axes locks out after five failures |
| Credential stuffing | Trying leaked username/password pairs on many sites | Same lockout plus Firebase rate limiting |
| Throttling | Deliberately slowing or blocking too many requests | DRF throttle scopes for users, PIN attempts, uploads, signups |
| Audit log | A permanent record of sensitive actions | `AuditLog` with a SHA-256 hash chain |
| Hash chain | Each record includes the hash of the previous record, so tampering is detectable | `AuditLog.previous_hash` and `entry_hash` |
| Append-only | Records can be added but not edited or deleted | Enforced in the model and queryset |
| PII | Personally Identifiable Information | Names, emails, mobile numbers, dates of birth, medical notes |
| Signed URL | A temporary link that grants access to a private file | Supabase Storage photo and document links |
| Secret | A credential the server must never expose | `DJANGO_SECRET_KEY`, Firebase service account, Supabase service key |

### 2.5 Data-integrity and concurrency terms

These are the terms that make a panel nod, because they show you understand what happens when two users act at the same time.

| Term | Plain-English meaning | How it is used here |
|---|---|---|
| Constraint | A database rule that rejects bad data even if application code is wrong | Unique, check, and foreign-key constraints |
| Foreign key | A column that points to a row in another table | `Attendance.player` points to a `User` |
| One-to-one | A relationship where each row has exactly one partner row | One `PlayerProfile` per player `User` |
| Unique constraint | No two rows may share the same value | One coordinator per club; one attendance row per player per session |
| Check constraint | A rule such as "effort must be between 0 and 100" | `attendance_effort_0_100` |
| Index | A lookup structure that makes queries faster | Player/date indexes on history tables |
| Race condition | A bug where the result depends on which of two simultaneous requests finishes first | Prevented with row locks and revision numbers |
| Atomic | "All or nothing"; a transaction either fully commits or fully rolls back | `transaction.atomic()` |
| Locking | Making one request wait so two requests cannot change the same row at once | `select_for_update()` |
| Optimistic concurrency | Assume no conflict, but send a version number so the server can detect one | `attendance_revision` and `If-Match` / expected revision |
| Idempotency | Repeating the same request has the same effect as doing it once | `requestId` / request key plus a stored payload hash |
| Idempotency key | A client-generated ID that identifies one logical operation | `request_key` on registration and attendance receipts |
| Payload hash | A fingerprint of the request body | Detects an idempotency key reused with different data |
| Outbox pattern | Save the intent to send a message in the database, then a worker sends it | `PushOutbox` plus `deliver_notifications` |
| Worker | A separate process that does background jobs | `python manage.py deliver_notifications` |
| Lease | A time-limited claim on a job so two workers do not process it twice | `lease_id` and `lease_until` on `PushOutbox` |
| Exponential backoff | Waiting longer after each failed retry | 30 seconds doubling up to one hour |
| At-least-once delivery | A message may be delivered more than once but never silently lost | Push delivery guarantee; `eventId` lets clients deduplicate |
| Signal-driven side effect | A model save automatically triggers history and notifications | `PlayerProfile` eligibility changes |
| Denormalization | Storing a copy of data to make reads faster | Latest development scores copied onto `PlayerProfile` |
| N+1 query | Accidentally running one extra query per row | Avoided with joins and correlated subqueries |
| Correlated subquery | A subquery that references the outer row | Latest player stats annotation |
| Migration drift | The database schema no longer matches the migration files | Checked in CI; must stay clean |

---

## 3. The five Django apps and what each owns

```text
backend/
  config/     project settings, root URLs, error translation, upload security
  accounts/   identity, clubs, users, guardian links, registration, permissions
  academy/    the football domain: players, attendance, injuries, matches,
              tournaments, notifications, audit log, growth statistics
  portal/     session-authenticated web pages for coordinators + public
              club-application API
  console/    a small browser shell that hosts the administration console
```

### `config` - the control room

- `settings.py` holds every environment-driven decision: database, cache, security headers, REST defaults, logging, Firebase path, email, and production requirements. It refuses to boot insecurely: production without `DJANGO_ALLOWED_HOSTS`, a strong `DJANGO_SECRET_KEY`, or `REDIS_URL` raises `ImproperlyConfigured`.
- `urls.py` is the front door. It mounts `admin/`, `api/` (accounts and academy), `api/public/` (portal), and `portal/`.
- `application_errors.py` defines transport-independent errors: `InvalidOperation` (400), `ForbiddenOperation` (403), `MissingResource` (404), `Conflict` (409).
- `api_errors.py` translates those errors into DRF responses, so services can raise business errors without importing HTTP classes.
- `upload_security.py` fully decodes and re-encodes images, parses PDFs, and enforces a byte limit. A file that claims to be a JPEG but is not will be rejected.

### `accounts` - who exists and which club they belong to

- `models.py` owns `Club`, the custom `User` (extends Django's `AbstractUser`), `GuardianLink`, and the registration receipt tables. A club is the tenancy boundary.
- `authentication.py` verifies Firebase ID tokens and maps them to local users.
- `permissions.py` builds role checks with `role_required(...)`.
- `services.py` provisions Firebase and local accounts, with compensation if something fails halfway.
- `registration_service.py` implements coordinator-driven player, guardian, and coach registration with idempotency.
- `throttling.py` applies the global API budget only to authenticated users, keyed by local user ID.
- `validators.py` and `storage.py` handle coach-license uploads.

### `academy` - the football domain

Models are split by topic instead of one giant file, then re-exported through `academy/models.py`:

| File | Owns |
|---|---|
| `model_players.py` | Age tiers, eligibility, player profile, assessment snapshots, development assessments, stats assessments, privacy PIN, eligibility history |
| `model_training.py` | Training sessions and their validation |
| `model_operations.py` | Attendance, attendance submissions, session confirmations, injuries, disputes, audit log |
| `model_tournaments.py` | Tournament schedules, age brackets, squads, fixtures |
| `model_match_performance.py` | Per-player match performance |
| `model_notifications.py` | Device tokens, notification inbox rows, push outbox |

Service and workflow modules keep business rules out of views:

- `attendance_service.py` - atomic roll-call replacement
- `eligibility_service.py` - authorized eligibility transition
- `pin_service.py` - PIN hashing and lockout
- `player_unlock.py` - short-lived signed unlock grants
- `notifications.py` - inbox and outbox creation
- `push_delivery.py` - leased, retryable FCM delivery
- `assessment_framework.py` - versioned five-domain framework
- `player_stats.py` - versioned game-style stat catalogs
- `growth.py` - transparent growth calculations
- `match_statistics.py` - match aggregate math
- `tournament_publication.py`, `tournament_rosters.py`, `tournament_results.py` - tournament lifecycle
- `schedule_conflicts.py` - training-versus-fixture conflicts
- `signals.py` - eligibility history and audit side effects
- `storage.py` - Supabase Storage REST calls and signed URLs
- `transactions.py` - a club-level lock decorator for scheduling writes

### `portal` - the coordinator web experience

This app exists because club coordinators use a normal web browser, not the mobile app. It uses Django sessions, forms, CSRF protection, and server-rendered templates. It also exposes one **public** API endpoint for mobile club applications, which is deliberately unauthenticated but heavily throttled.

### `console` - the admin console shell

A small template-rendering view (`console/views.py`) that hosts the browser administration console. It holds no domain rules.

---

## 4. One request, step by step

Take a coach opening the squad list: `GET /api/players/` with a Firebase token.

1. **Web server.** Gunicorn (production) or `manage.py runserver` (development) accepts the HTTP request.
2. **Middleware.** Security headers, CORS, session, CSRF, and Axes run in order. For this API call, sessions and CSRF do not authenticate it; the Bearer token will.
3. **URL routing.** `config/urls.py` sends `/api/` to `accounts.urls`, then `academy.urls`. The path `players/` maps to `SquadListView`.
4. **Authentication.** DRF calls `FirebaseAuthentication.authenticate`. It reads the `Authorization` header, verifies the ID token with the Firebase Admin SDK (including revocation), finds the local `User` by `firebase_uid`, and rejects the request if the user is inactive or has no active club.
5. **Permission check.** DRF checks the view's permission classes. The default is `IsAuthenticated`; the view then applies role rules. A player or guardian cannot use a coach-only query.
6. **Throttling.** The authenticated-user throttle checks the request budget for this user ID.
7. **View logic.** `SquadListView.get` derives the club from `request.user.club` - never from a client-supplied club ID - filters players to that club, and selects related rows to avoid extra queries.
8. **Serialization.** `serializer_players.py` turns model rows into camelCase JSON that matches the Flutter entities. Photo paths become signed URLs, never raw storage paths.
9. **Response.** DRF returns `200 OK` with a JSON array. Errors raised as `ApplicationError` become 400, 403, 404, or 409 through `config/api_errors.py`.
10. **Logging.** Request bodies, tokens, and student data are deliberately not logged.

> Defense sentence: "Authentication proves identity, authorization decides access, the view derives the tenant from the authenticated user, and the serializer controls exactly which fields leave the server."

---

## 5. Authentication and authorization

### 5.1 Mobile: Firebase proves identity

`accounts/authentication.py` does the following:

1. Requires `Authorization: Bearer <Firebase ID token>`. If the header is missing, it returns `None` so Django admin sessions can still work.
2. Initializes the Firebase Admin SDK from a service-account JSON file that is kept out of git.
3. Verifies the token signature, expiry, and revocation. Revocation is checked even on reads because read endpoints expose household, medical, and academic data.
4. Looks up `User` by `firebase_uid` where `is_active=True`. An unknown Firebase account is rejected: account creation is admin- or coordinator-controlled, so an unprovisioned UID must not be allowed in.
5. Rejects non-admin users with no club or an inactive club.
6. Returns `(user, decoded_token)`.

If verification fails, the response is `401 Unauthorized`, not `403 Forbidden`, because `authenticate_header` returns a Bearer challenge.

### 5.2 Web: Django sessions

The portal and admin use Django's session cookie. This is a different authentication path from the mobile API and is protected by:

- `django-axes`, which locks a `(username, IP)` pair after five failed logins for 30 minutes and resets on success. Locking the pair, not just the username, prevents an attacker from locking a real user out by guessing their email.
- CSRF middleware, so another site cannot silently submit actions as a logged-in coordinator.
- Argon2id password hashing.
- Secure cookies, HSTS, and SSL redirect when `DEBUG` is off.

### 5.3 Roles

Roles are stored in `User.role` and are the single source of truth for role permissions (see `docs/decisions/0001-roles-source-of-truth.md`). Django groups are intentionally unused and hidden in the admin.

| Role | Plain meaning | Typical abilities |
|---|---|---|
| `ADMIN` | Super Admin | Creates clubs and coordinators; sees across clubs; uses Django admin and admin API |
| `COORDINATOR` | Club Coordinator | Owns exactly one club; registers players, guardians, and coaches; reviews club applications; publishes tournaments; reviews injuries and eligibility |
| `COACH` | Coach | Records attendance, assessments, matches, and injuries for their club; creates sessions and tournament entries |
| `PLAYER` | Player | Views their own profile, schedule, confirmations, notifications; sets a privacy PIN |
| `GUARDIAN` | Guardian | Views linked children's data, subject to the privacy PIN; receives notifications |

Role checks are centralized in `accounts/permissions.py`:

```python
IsAdmin = role_required(Roles.ADMIN)
IsCoordinator = role_required(Roles.COORDINATOR)
IsCoach = role_required(Roles.COACH)
IsPlayer = role_required(Roles.PLAYER)
IsGuardian = role_required(Roles.GUARDIAN)
```

### 5.4 Multi-tenancy - the most important authorization idea

A **club** is the tenant. Every coordinator owns exactly one club. A database constraint, `one_coordinator_per_club`, enforces that. Every player, coach, and guardian belongs to one club through `User.club`.

The server never trusts a club ID sent by the client. It derives the club from the authenticated user:

- A coordinator's club is `request.user.club`.
- A player's club is `player.user.club`, which must equal the requester's club for coach and coordinator actions.
- A super admin has no club and is the only role allowed to cross club boundaries.

Defense sentence: "Tenant isolation is single-sourced on `User.club`, and the server derives it from the session or token rather than accepting it as input."

### 5.5 Household privacy for players

Player profiles and linked-guardian data are sensitive. Two mechanisms protect them:

1. **Privacy PIN.** A player may set a 4-6 digit PIN. It is hashed with Django's Argon2-first hasher; plaintext is never stored or logged. Five wrong attempts lock the PIN for 15 minutes (`academy/pin_service.py`).
2. **Unlock grant.** After a successful PIN verification, the server issues a signed, short-lived token (10 minutes) bound to both the requesting user and the player (`academy/player_unlock.py`). It is sent in the `X-Player-Unlock` header. The token cannot be reused for another player or another user.

The PIN is a household privacy gate, not a login credential. The user is already authenticated; the PIN decides whether this particular family member may see the profile.

---

## 6. The database model in plain language

### 6.1 The shape of the data

```text
Club (tenant)
  |-- User (role = COORDINATOR | COACH | PLAYER | GUARDIAN, club = this club)
  |-- TrainingSession -> Attendance -> (one row per player per session)
  |-- TournamentSchedule -> TournamentAgeBracket -> TournamentSquad -> entries
  |                     -> TournamentFixture -> FootballMatch -> performances
  |-- Match, InjuryRecord, Dispute, NotificationRecord, PushOutbox, AuditLog

Player (User with role=PLAYER)
  |-- PlayerProfile (one-to-one: age, tier, position, ratings, eligibility)
  |     |-- PlayerAssessmentSnapshot (immutable 0-99 history)
  |     |-- PlayerDevelopmentAssessment (immutable five-domain history)
  |     |-- PlayerStatsAssessment (immutable game-style stats history)
  |     |-- PlayerPrivacyPin (one-to-one)
  |     |-- EligibilityHistory (append-only status changes)
  |-- Attendance, SessionConfirmation, InjuryRecord, Dispute, match performances

GuardianLink (guardian User -> player User, same club)
```

### 6.2 Tables a beginner should be able to name

| Model | Plain description | Important rules |
|---|---|---|
| `Club` | One academy or school club | Unique name and slug; `is_active` freezes access without deleting data |
| `User` | One account | Custom user model; `firebase_uid` unique; `role`; `club` protected from deletion |
| `GuardianLink` | Connects a guardian to a player | Both must be active, same club; validated on every save, including bulk create |
| `PlayerRegistration` / `MemberRegistration` | Receipts that make registration retries safe | Unique `(coordinator, request_key)`; stores a payload hash, never credentials |
| `PlayerProfile` | The football card | One per player; stored tier; six outfield and six goalkeeper ratings; eligibility |
| `TrainingSession` | A scheduled practice | Validates paired 12-hour times; start before end; tracks `attendance_revision` |
| `Attendance` | One player's mark for one session | Unique per player/session; effort 0-100; performance 0-10; scores only allowed when present |
| `AttendanceSubmission` | Receipt for an idempotent roll-call save | Unique `(coach, request_key)`; stores payload hash and committed revision |
| `AssessmentSnapshot` | Frozen copy of a coach's 0-99 evaluation | Append-only by design; used for history and growth |
| `PlayerDevelopmentAssessment` | Frozen five-domain evaluation | Separate table so legacy 0-99 values are never confused with framework scores |
| `EligibilityHistory` | Every eligibility change | Append-only; written by a model signal so every write path is covered |
| `InjuryRecord` | A private injury report | Reporter may edit while pending; coordinator confirms or rejects; clinical changes go through a review request |
| `Dispute` / `DisputeResponse` | A ticket and its append-only thread | Thread entries are never edited or deleted |
| `AuditLog` | Global sensitive-change record | Append-only, hash-chained, sequence-numbered |
| `TournamentSchedule` | An uploaded tournament plan | Publication validates brackets, fixtures, and conflicts first |
| `TournamentSquad` | A published roster for a bracket | Entries are validated against age tier and club |
| `NotificationRecord` | One inbox row for one user | Read state is per user; title/body are bounded |
| `PushOutbox` | A durable intent to send push notifications | Leased by a worker; retries with backoff; dead tokens removed |

### 6.3 Why constraints matter

Application code can have bugs. Database constraints are a second line of defense:

- `one_coordinator_per_club` - a club cannot end up with two coordinators.
- `unique_player_registration_request` - a double-tapped "Register" button cannot create two players.
- `academy_unique_attendance_request` - a retried roll call returns the original result.
- `unique_together ('player', 'session')` - one attendance row per player per session.
- `attendance_scores_require_present` - effort and performance cannot be recorded for an absent player.
- `academy_one_pending_injury_update` - an injury cannot have two pending recovery requests.
- Foreign keys with `PROTECT`, `CASCADE`, or `SET_NULL` chosen deliberately: deleting a club is blocked while members exist, deleting a player cascades their private domain rows, and deleting an actor sets historical references to null so the history row survives.

---

## 7. Key features explained for a newbie

For each feature: **what it is**, **how it works**, **why it matters**, and **where to look**.

### 7.1 Club registration and coordinator approval

**What it is.** A person applies to create a club by submitting the coordinator's name, email, password, club name, school affiliation, head coach, CVFA membership, and a coach license file. The application creates a club and an **inactive** coordinator account.

**How it works.** The public mobile endpoint `POST /api/public/club-registrations/` (`portal/api_views.py`) accepts a multipart form, validates it with the same `CoordinatorSignupForm` used by the web portal, creates the club with a unique slug, provisions the Firebase identity and local user with `is_active=False`, and emails the configured Super Admin recipients. The account cannot log in until a Super Admin approves it. The endpoint is unauthenticated but throttled to 5 requests per hour per client.

**Why it matters.** Self-service signup without automatic access: anyone can apply, but only an administrator can activate a tenant. This prevents unvetted clubs from entering the system.

**Where.** `portal/api_views.py`, `portal/services.py::register_coordinator`, `accounts/services.py::provision_club_coordinator`, `accounts/models.py::ClubRegistrationEmailRecipient`.

### 7.2 Coordinator-driven account provisioning

**What it is.** Once approved, a coordinator creates player, guardian, and coach accounts for their own club. The coordinator never types a club ID.

**How it works.** `accounts/registration_service.py` requires an active coordinator with an active club, locks the club row, checks for duplicate email and mobile number, provisions the Firebase user and local row, writes a registration receipt, and records an audit entry. Player registration also provisions or links a guardian and creates the player profile with an age-derived tier.

**Idempotency.** The client sends a `requestId`. The server stores it on a receipt together with a SHA-256 hash of the payload. If the same request arrives again with the same payload, the server returns the original result instead of creating a duplicate. If the same key arrives with different data, it returns `409 Conflict`.

**Failure compensation.** Firebase is outside the SQL transaction. If the database transaction fails after a Firebase account was created, the code deletes the newly created Firebase identities. If that cleanup itself fails, it records the UID in `FirebaseProvisioningCleanup` so `retry_provisioning_cleanup` can try again later.

**Why it matters.** It shows you understand that two systems cannot share one atomic transaction, and you need a compensation strategy rather than pretending they can.

**Where.** `accounts/registration_service.py`, `accounts/services.py`, `accounts/management/commands/retry_provisioning_cleanup.py`.

### 7.3 Attendance: atomic, conflict-aware, and retry-safe

**What it is.** A coach submits the complete roll call for one training session: a list of players with status (`PRESENT`, `ABSENT`, `EXCUSED`), optional effort (0-100), optional performance (0-10), and a note.

**How it works.** `academy/attendance_service.py::replace_attendance` runs inside one transaction and performs these checks in order:

1. The caller is a coach with a club.
2. Lock the club row, then lock the session row. Everyone takes locks in the same order, which prevents deadlocks.
3. The session belongs to the coach's club.
4. If a `request_key` was already used, compare the stored payload hash. Same payload: return the original submission. Different payload: `409` with `ATTENDANCE_REQUEST_KEY_REUSED`.
5. If the client sent an expected revision (`If-Match` / expected revision) and it no longer matches `session.attendance_revision`, return `409 ATTENDANCE_REVISION_CONFLICT` with both revisions. This is optimistic concurrency: the client must reload the latest roll call.
6. Reject cancelled sessions, sessions locked 48 hours after they end, and dates in the future.
7. Reject duplicate players and any player not in the coach's club.
8. Upsert each record, delete rows for players omitted from the new complete list, mark a scheduled session as completed, and increment the revision.
9. Store the receipt and write an audit entry.

**Why it matters.** This is the strongest "backend engineering" story in the project. It combines authorization, tenant scoping, a transaction, row locking, idempotency, optimistic concurrency, time-window rules, and database constraints. A panel will likely ask "what if two coaches save at the same time?" The answer: the club and session rows are locked, and the revision check rejects the stale save with a 409 instead of silently overwriting.

**Where.** `academy/attendance_service.py`, `academy/model_operations.py::Attendance`, `academy/serializer_workflows.py::AttendanceBatchSerializer`, `academy/view_training.py::SessionAttendanceView`.

### 7.4 Three separate assessment scales

This is a common source of confusion, so learn the distinction clearly. The system deliberately keeps three different evaluation concepts in three different tables.

| Scale | What it measures | Range | Storage |
|---|---|---|---|
| FUT-style player card | Six outfield attributes (pace, shooting, passing, dribbling, defending, physical) or six goalkeeper attributes | 0-99 each | `PlayerProfile`, with immutable history in `PlayerAssessmentSnapshot` |
| FootPath Development Framework | Five domains: technical, tactical, physical, mental, social/values | 1-5 per indicator, or "Not observed" | `PlayerDevelopmentAssessment`, latest copy on `PlayerProfile` |
| Player Stats catalog | Game-style stats for a role group (goalkeeper, defender, midfielder, attacker) | 0-99 plus overall | `PlayerStatsAssessment` |

**Why separate.** A legacy 0-99 baseline must never be mistaken for a 1-5 development score. The code-owned, versioned framework (`assessment_framework.py`, `FRAMEWORK_VERSION = 1`) means an old assessment can always be interpreted against the exact catalog that validated it. New rules arrive as a new version, not as a silent change to the meaning of old scores.

**Why immutable.** History tables reject updates (`PlayerStatsAssessment.save` raises if the row already has a primary key). The current profile holds the latest values so roster reads stay fast, while the history tables remain the evidence.

**Where.** `academy/model_players.py`, `academy/assessment_framework.py`, `academy/player_stats.py`, `academy/serializer_players.py`.

### 7.5 Eligibility with automatic history

**What it is.** Academic eligibility is a status flag: `ELIGIBLE`, `NOT_ELIGIBLE`, `PENDING`, or `ACADEMIC_WARNING`. It applies only to school-affiliated clubs and stores no grades.

**How it works.** `academy/eligibility_service.py` authorizes the change (admin or same-club coordinator), locks the profile, checks that the club allows academic eligibility, writes the new status, and lets the save complete. A `pre_save` signal stashes the old value; a `post_save` signal compares it and, if it changed, writes an `EligibilityHistory` row, mirrors it to `AuditLog`, and queues a notification to the player and linked guardians.

**Why a signal.** Eligibility can be edited from the Django admin, the console, and the API. A view-level hook would cover only one path. The model signal covers every write path, and because it runs inside the same transaction, a rolled-back edit leaves no trail.

**Why it matters.** It demonstrates "single source of truth" and "side effects at the model boundary" thinking. Also note the privacy rule: no grade is ever stored, only a status.

**Where.** `academy/signals.py`, `academy/eligibility_service.py`, `academy/model_players.py::EligibilityHistory`.

### 7.6 Injury workflow with coordinator review

**What it is.** A private injury record that can be reported by a player, linked guardian, coach, or coordinator, then confirmed, rejected, updated, or archived under coordinator control.

**How it works.** A new report starts as `PENDING`. The reporter may edit it while pending. A coordinator confirms or rejects it. After confirmation, clinical changes such as moving to `RECOVERING` or `RECOVERED` are proposed through `InjuryStatusUpdateRequest`; only one update may be pending per injury (database constraint). The coordinator approves or rejects each proposal. Archiving is also coordinator-only. Visibility is restricted to the care team: the player, linked guardians, same-club coaches, and the coordinator.

**Why it matters.** It protects medical data, prevents a coach from unilaterally clearing a player to play, and keeps an auditable sequence of who proposed and who approved each change.

**Where.** `academy/view_injuries.py`, `academy/injury_service.py`, `academy/model_operations.py`.

### 7.7 Disputes as append-only tickets

**What it is.** A coach can raise a concern about attendance, assessment, eligibility, conduct, or something else. A dispute has a status (`OPEN`, `UNDER_REVIEW`, `RESOLVED`, `DISMISSED`) and a conversation thread.

**How it works.** `DisputeResponse` rows are append-only. A response may carry a status change, which the create view applies to the parent dispute. The thread is the audit trail; nothing is edited or deleted.

**Why it matters.** It shows a clean separation between "current state" (the dispute status) and "history" (the thread), and it shows that not every audit need is served by one generic log.

**Where.** `academy/dispute_service.py`, `academy/view_disputes.py`, `academy/model_operations.py`.

### 7.8 Training sessions and tournament scheduling

**What it is.** Coaches create training sessions with a date, paired 12-hour start/end times, location, focus, age tiers, objectives, equipment, and instructions. Coordinators create tournament schedules, age brackets, squads, and fixtures.

**How it works.** `TrainingSession.validate_time_window` normalizes and validates the time strings and requires start before end. Scheduling writes are wrapped in `club_write_transaction`, which locks the club row before touching child rows, so two requests cannot create overlapping schedules unpredictably. Tournament publication is a separate workflow: it validates the schedule's `publication_errors()`, detects training-session conflicts, and either refuses with details or cancels the conflicting training sessions after explicit confirmation. Publishing, squad publication, and fixture results are audited and notify the affected players and guardians.

**Why it matters.** It shows a real multi-step workflow with preconditions, conflict detection, explicit confirmation for destructive side effects, and notifications.

**Where.** `academy/view_training.py`, `academy/model_training.py`, `academy/tournament_publication.py`, `academy/schedule_conflicts.py`, `academy/view_tournaments.py`, `academy/view_tournament_brackets.py`.

### 7.9 Notifications: inbox first, push second

**What it is.** When something relevant happens (new session, updated session, cancelled session, published roster, saved assessment, changed eligibility), the affected users get an in-app notification and, if they have a device, a push notification.

**How it works.** `academy/notifications.py` does no network I/O. It writes one `NotificationRecord` per recipient (the durable inbox) and one `PushOutbox` job inside the caller's transaction. A separate worker, `python manage.py deliver_notifications`, claims jobs under a lease, sends them to Firebase Cloud Messaging in batches of at most 500, removes dead tokens, and retries failures with exponential backoff up to one hour. Delivery is at-least-once; the stable `eventId` lets clients deduplicate.

**Why it matters.** This is the **transactional outbox pattern**. If the server wrote the database change and then called Firebase directly, a network failure could lose the notification or make the request slow. Saving the intent first and delivering later decouples the user-facing request from the external service. A panel loves this answer because it shows awareness of distributed-system failure modes.

**Where.** `academy/notifications.py`, `academy/push_delivery.py`, `academy/management/commands/deliver_notifications.py`, `academy/view_notifications.py`.

### 7.10 Audit log with tamper evidence

**What it is.** A permanent record of sensitive actions: account creation, role changes, attendance replacement, eligibility changes, tournament publication, photo updates, and more.

**How it works.** `AuditLog.record()` appends a row with an increasing `sequence`, the previous row's hash, and its own SHA-256 hash computed over the previous hash, action, target, detail, timestamp, sequence, and actor identifier. In PostgreSQL it takes an advisory transaction lock so two writers cannot both read the same "previous" row. The queryset blocks `update()` and `delete()`, the model blocks saving an existing row, and the admin blocks those verbs. `manage.py verify_audit_log` recomputes the chain and reports the first broken row.

**Why it matters.** Ordinary logs can be edited by anyone with database access. A hash chain makes tampering detectable. Be honest about the limit: this is tamper-**evident**, not tamper-**proof**. Someone who can rewrite the whole chain can forge it; real tamper-proofing needs an external anchor or write-once storage.

**Where.** `academy/model_operations.py::AuditLog`, `academy/management/commands/verify_audit_log.py`.

### 7.11 Growth and match statistics

**What it is.** Read-only analytics that compare a player's recent performance with their previous performance.

**How it works.** `academy/growth.py` accepts a shared filter contract: range (`last5`, `last10`, `last30days`, `last90days`, `all`), optional explicit dates, and category (`assessment`, `training`, `regular_match`, `tournament`, `all`). It limits history to 100 rows. It splits the ordered rows into equal recent and previous windows, computes averages with decimal half-up rounding, and classifies each change as `IMPROVING`, `STABLE`, `NEEDS_ATTENTION`, or `INSUFFICIENT_DATA`. Classification requires a minimum sample size and a threshold (for example, 0.25 for development domains, 0.3 for match rating, 3.0 for effort). Match metrics are normalized per 90 minutes where meaningful.

**Why it matters.** It is deterministic arithmetic, not AI. It is designed to be explainable: every classification has a documented threshold and a visible sample size. It also avoids manufacturing improvement by comparing only indicators observed in both assessments.

**Where.** `academy/growth.py`, `academy/match_statistics.py`, `academy/view_match_analysis.py`.

### 7.12 Photos and documents: private storage, signed links

**What it is.** Player photos, coach licenses, and tournament schedule documents are stored in private Supabase Storage buckets.

**How it works.** `academy/storage.py` calls the Supabase Storage REST API with the server-only service key. Uploads are fully decoded and sanitized first (`config/upload_security.py`): the file must be a real JPEG, PNG, WebP, or PDF, within a byte limit, with dangerous content rejected. The database stores only an object path. When the API returns a photo, it generates a short-lived signed URL (cached in Redis/local cache) instead of exposing the raw path. Deleting or replacing a file invalidates the cached URL.

**Why it matters.** The mobile app never receives storage credentials. Private buckets plus signed URLs mean a leaked URL expires. And validating file content by decoding it, not by trusting the extension or content type, prevents a malicious upload disguised as an image.

**Where.** `academy/storage.py`, `config/upload_security.py`, `accounts/storage.py`, `academy/view_administration.py`, `accounts/views.py`.

---

## 8. Configuration and production behavior

### 8.1 Environment variables you should recognize

| Variable | Purpose | Required in production |
|---|---|---|
| `DJANGO_SECRET_KEY` | Signs sessions, CSRF tokens, and unlock grants | Yes, long and high-entropy |
| `DJANGO_DEBUG` | Turns debug mode on or off | Must be `0` |
| `DJANGO_ALLOWED_HOSTS` | Hostnames Django will answer for | Yes |
| `CORS_ORIGINS` | Allowed browser origins | Yes |
| `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_PORT`, `DB_SSLMODE` | PostgreSQL connection | Yes |
| `REDIS_URL` | Shared cache for throttles, lockouts, and signed-URL caching | Yes |
| `FIREBASE_CREDENTIALS` | Path to the Firebase service-account JSON | Yes |
| `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_PHOTO_BUCKET`, `SUPABASE_LICENSE_BUCKET`, `SUPABASE_SCHEDULE_BUCKET` | Private file storage | For file features |
| `SENTRY_DSN` | Optional error monitoring | Optional |
| `EMAIL_*` | SMTP settings for club-application alerts | For email alerts |
| `TRUSTED_PROXY_COUNT` | Number of proxies in front of Django, so Axes reads the real client IP | If behind a proxy |

`settings.py` fails fast in production: no allowed hosts, a weak secret, no PostgreSQL, or no Redis stops startup instead of running in an unsafe state.

### 8.2 Middleware order

1. `SecurityMiddleware` - HTTPS redirect, HSTS, content-type sniffing protection.
2. `WhiteNoiseMiddleware` - serves collected static files.
3. `CorsMiddleware` - browser cross-origin rules.
4. `SessionMiddleware` and `CommonMiddleware`.
5. `CsrfViewMiddleware`.
6. `AuthenticationMiddleware` - attaches the session user.
7. `MessageMiddleware` and `XFrameOptionsMiddleware`.
8. `PortalSecurityHeadersMiddleware` - strict Content-Security-Policy for portal pages.
9. `AxesMiddleware` - must be last so it sees the resolved user.

### 8.3 Rate limits

| Scope | Default | What it protects |
|---|---|---|
| `user` | 1200/hour | Overall authenticated API budget |
| `pin` | 30/hour | Privacy PIN guessing |
| `uploads` | 20/hour | Photo and document uploads |
| `club_registration` | 5/hour | Public club applications |
| `account_admin` | 120/hour | Admin account operations |

Portal web endpoints have their own cache-backed limiter (`portal/ratelimit.py`).

### 8.4 Production runtime

`Dockerfile` uses Python 3.12 slim, installs hashed lockfile dependencies, collects static files, runs as a non-root user (UID 10001), and starts Gunicorn with three workers. The container health check calls `/api/ready/`, which checks dependencies, while `/api/health/` is a cheap liveness probe.

---

## 9. Security checklist to memorize

**Identity and access**

- Firebase verifies mobile identity; Django never trusts client-supplied role or club.
- Revocation is checked on every API request, including reads.
- Non-admin users need an active club; inactive users and clubs are rejected.
- Role checks are centralized in `accounts/permissions.py`.
- Every tenant-scoped query filters by `request.user.club`.
- Guardian access goes through `GuardianLink` and `valid_guardian_links()`.
- Player privacy uses a hashed PIN plus a short-lived, user-and-player-bound unlock token.

**Data integrity**

- Transactions wrap multi-row writes.
- Row locks serialize attendance, registration, and tournament writes.
- Unique and check constraints back up application validation.
- Idempotency keys plus payload hashes make retries safe.
- Revision numbers detect stale writes.

**Input and files**

- Serializers and forms validate all input.
- Uploads are size-limited, decoded, sanitized, and re-encoded.
- Client filenames are never trusted; stored names are random UUIDs.
- Service keys stay on the server; clients get signed URLs.

**Secrets and transport**

- `DEBUG=0` enables HTTPS redirect, HSTS for one year, secure cookies, and content-type sniffing protection.
- Production refuses to start with weak secrets or without allowed hosts, PostgreSQL, and Redis.
- Firebase, Supabase, database, and Django secrets live in ignored files or environment variables.
- Logs deliberately omit request bodies, tokens, passwords, and student data.

**Web-specific**

- CSRF protection for session-authenticated forms.
- Axes lockout for brute-force login attempts.
- Strict Content-Security-Policy on portal pages.
- Explicit CORS allow-list in production, never a wildcard.

**Accountability**

- Append-only audit log with hash chain and a verification command.
- Eligibility history and dispute threads are append-only.
- Notifications persist the inbox row before any network delivery.

---

## 10. Testing the backend

The backend uses Django's test runner with DRF's `APITestCase`. There are more than 300 test functions across `academy/test_*.py`, `accounts/test_*.py`, and `portal/test_*.py`.

Key testing techniques you should be able to explain:

- **Authentication is bypassed with `force_authenticate`**, and Firebase is mocked, so tests are fast and deterministic. The tests verify authorization logic, not Google's servers.
- **Role and tenant isolation tests** create two clubs and assert that one club cannot read or write the other's data.
- **Concurrency tests** (`test_postgres_concurrency.py`) exercise row locking and revision conflicts against PostgreSQL.
- **Idempotency tests** replay the same request key and assert there is exactly one row and one audit entry.
- **Constraint tests** assert that direct database writes with bad values are rejected.
- **Wire-contract tests** assert the JSON field names the Flutter client parses.
- **Architecture tests** (`test_architecture.py`) enforce layering rules, such as views not importing each other's internals.
- **Audit chain tests** verify that tampering is detected.

Commands, run from `backend/` with the virtual environment activated:

```bash
python manage.py test
python manage.py test academy.test_integrity_fixes
python manage.py check
python manage.py check --deploy
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
```

CI runs lint, the Django test suite, and migration-drift checks, so the repository is expected to stay clean. Do not claim a specific pass count unless you have run the suite yourself.

---

## 11. Defense questions and model answers

Answer in three beats: the plain idea, the mechanism, and the tradeoff or limit.

**1. "What does the backend do?"**
It authenticates users through Firebase, authorizes every action by role and club, enforces the football workflows in application services, and stores data in a relational database with constraints, transactions, and an audit trail. It also sends push notifications through an outbox worker and serves private files through signed URLs.

**2. "Why Django and DRF?"**
Django provides a mature ORM, migrations, sessions, admin, forms, and security middleware. DRF adds JSON serialization, authentication and permission hooks, throttling, and consistent error handling. Together they let a small team deliver a secure, testable API without building those pieces from scratch.

**3. "How do you know who the user is?"**
The mobile app sends a Firebase ID token in the `Authorization` header. `FirebaseAuthentication` verifies signature, expiry, and revocation with the Firebase Admin SDK, then loads the local user by `firebase_uid`. The web portal uses a Django session cookie instead.

**4. "What stops a coach from seeing another club's players?"**
Every query derives the club from `request.user.club` and filters on it. The client never supplies a club ID that the server trusts. Role checks and object-level checks run before any read or write, and tests create two clubs and assert isolation.

**5. "What is the difference between authentication and authorization here?"**
Firebase answers "who are you?" Django answers "what may you do?" A valid token with no provisioned active account, no club, or an inactive club is rejected. The token itself never carries permissions.

**6. "Two coaches save attendance at the same time. What happens?"**
The transaction locks the club row and the session row, so writes serialize. The second save may still be based on stale data, so the revision check rejects it with `409 ATTENDANCE_REVISION_CONFLICT` and returns both the expected and current revision. The client reloads and retries. The user gets a clear conflict instead of a silent overwrite.

**7. "The same save request is retried because the network dropped. Does it duplicate data?"**
No. The client sends a request key. The server stores it on `AttendanceSubmission` with a hash of the payload and a unique constraint on `(coach, request_key)`. A retry with the same payload returns the original submission; a retry with different data returns a conflict.

**8. "Why does the notification system use an outbox?"**
Calling Firebase inside the request would make the request slow and could lose a notification if the network failed after the database commit. Instead, the inbox row and outbox job are written in the same transaction, and a worker delivers later with leases, retries, and dead-token cleanup. Delivery is at-least-once, with an event ID for deduplication.

**9. "What happens if Firebase account creation succeeds but the database save fails?"**
The database transaction rolls back, then the code deletes the newly created Firebase identities. If that cleanup also fails, the UID is stored in `FirebaseProvisioningCleanup` and retried by a management command. This is a compensating transaction, not a distributed transaction.

**10. "Why is the audit log hash-chained?"**
Each row includes a SHA-256 hash over its content and the previous row's hash. Editing or removing a row breaks the chain, and `verify_audit_log` reports the first break. It is tamper-evident, not tamper-proof, because someone with full database control could rebuild the chain. Stronger guarantees would require an external anchor.

**11. "Why are there three assessment scales?"**
They answer different questions. The FUT-style 0-99 card is a familiar player profile, the five-domain 1-5 framework is a development rubric, and the stats catalog is a role-specific game-style view. Keeping them in separate tables prevents a legacy 0-99 value from being misread as a framework score. Development catalogs are versioned in code so old assessments stay interpretable.

**12. "How do you keep player data private from other family members?"**
A player can set a 4-6 digit PIN, stored only as an Argon2 hash. Five failures lock it for 15 minutes. A successful check issues a signed 10-minute unlock grant bound to both the requesting user and the player, sent in `X-Player-Unlock`. It is a household privacy gate on top of authentication, not a second login.

**13. "How do you handle file uploads safely?"**
The server checks the declared type, reads at most the allowed number of bytes, fully decodes the image or parses the PDF, rejects malformed or dangerous content, re-encodes the file, stores it under a random name in a private bucket, and returns a short-lived signed URL. The client never receives storage credentials.

**14. "What would you improve if you had more time?"**
Give an honest, specific answer: push delivery is at-least-once, not exactly-once; the signed-URL cache is per-process if Redis is unavailable in development; the audit chain is tamper-evident rather than externally anchored; and the system relies on Firebase for mobile identity, so Firebase availability is a dependency. Pick one and describe the concrete next step.

> Delivery tip: when you do not know, say what you would check. "I would trace it from the URL to the view to the service to the model" is a strong answer; inventing a fact is not.

---

## 12. A 5-minute backend demo walkthrough

Use two browser tabs or a REST client such as curl. Have the code open at the side.

1. **Show the health probe.** `GET /api/health/` returns `{"status": "ok"}` quickly. Then mention `GET /api/ready/` checks dependencies for deployment.
2. **Show rejection without a token.** Call `GET /api/players/` with no header. Expect `401` with a Bearer challenge.
3. **Show rejection with a token but no account.** Explain that an unknown Firebase UID is rejected; provisioning is controlled.
4. **Show the authenticated call.** Call `GET /api/auth/me/` with a coach token. Point out that reaching this endpoint proves the token was verified and mapped to an active club account.
5. **Show tenant scoping.** Call `GET /api/players/`. Point to `request.user.club` in `view_players.py`.
6. **Show a rule, not just a query.** Open `attendance_service.py` and walk through the lock, the idempotency check, the revision conflict, and the 48-hour lock. You do not need to run it; the code and a test name are enough.
7. **Show the outbox.** Open `notifications.py`. Show that it only writes database rows, then show the `deliver_notifications` command and the retry/backoff logic.
8. **Show the audit trail.** Open `AuditLog.record` and `verify_audit_log`. Explain the hash chain in one sentence.
9. **Close with the boundary.** "The backend is the only trusted component. It verifies identity, derives the tenant, enforces workflows, and records evidence. The client is treated as untrusted."

---

## 13. Common mistakes to avoid in the defense

- **Do not say "Firebase authorizes the user."** Firebase authenticates. Django authorizes.
- **Do not say "the app sends the club ID."** The server derives the club from the authenticated account.
- **Do not say "we use AI" for growth analytics.** It is deterministic arithmetic with documented thresholds.
- **Do not say "the audit log cannot be tampered with."** Say "tampering is detectable" and explain the limitation.
- **Do not say "the database is Supabase."** Supabase can host PostgreSQL and object storage, but Django owns the schema and rules. Supabase Auth and row-level security are not used.
- **Do not claim a feature is finished because an endpoint exists.** Check the workflow and tests. For example, notifications have a durable inbox and a worker, but delivery is at-least-once.
- **Do not read code line by line.** Name the file, the mechanism, and the reason.

---

## 14. One-page recall sheet

```text
STACK        Django 5.2 + DRF 3.16, Python 3.12
IDENTITY     Firebase ID token -> FirebaseAuthentication -> local User by firebase_uid
WEB LOGIN    Django session + Axes lockout + CSRF
ROLES        ADMIN, COORDINATOR, COACH, PLAYER, GUARDIAN
TENANT       Club; server derives it from User.club, never from client input
DATABASE     SQLite for dev/test; PostgreSQL (optionally Supabase-hosted) in production
FILES        Private Supabase buckets + short-lived signed URLs
PUSH         Inbox row + PushOutbox in one transaction; worker with lease/retry
HISTORY      Append-only eligibility history, dispute thread, hash-chained AuditLog
ATTENDANCE   Atomic replace + club/session locks + idempotency key + revision check
ERRORS       400 invalid, 401 unauthenticated, 403 forbidden, 404 missing, 409 conflict, 429 throttled
TESTS        APITestCase, mocked Firebase, role/tenant isolation, concurrency, constraints
```

**The sentence that ties it together:** The backend is a Django API that verifies Firebase identity, derives the tenant from the authenticated account, enforces role- and club-scoped workflows inside database transactions, and records tamper-evident history while delegating push delivery and private file storage to durable, retryable adapters.

---

## 15. Where to look in the repository

| Question | File |
|---|---|
| What settings and security rules exist? | `backend/config/settings.py` |
| What URLs exist? | `backend/config/urls.py`, `accounts/urls.py`, `academy/urls.py`, `portal/urls.py` |
| How is a mobile token verified? | `backend/accounts/authentication.py` |
| How are roles enforced? | `backend/accounts/permissions.py`, plus role checks in each view module |
| How are clubs and users modeled? | `backend/accounts/models.py` |
| How are accounts provisioned safely? | `backend/accounts/services.py`, `registration_service.py` |
| How is attendance saved? | `backend/academy/attendance_service.py` |
| How is eligibility history created? | `backend/academy/signals.py`, `eligibility_service.py` |
| How do notifications work? | `backend/academy/notifications.py`, `push_delivery.py` |
| How is the audit log protected? | `backend/academy/model_operations.py`, `management/commands/verify_audit_log.py` |
| How do tournaments publish? | `backend/academy/tournament_publication.py`, `schedule_conflicts.py` |
| How is growth calculated? | `backend/academy/growth.py`, `match_statistics.py` |
| How are files stored? | `backend/academy/storage.py`, `backend/config/upload_security.py` |
| How is the public club application handled? | `backend/portal/api_views.py`, `portal/services.py`, `portal/forms.py` |
| What is tested? | `backend/*/test_*.py` |
| How does production run? | `backend/Dockerfile`, `compose.production.yml`, `docs/PRODUCTION-OPERATIONS.md` |

---

*Study method: read one section, close the document, and explain it out loud in your own words using the file names as anchors. If you can explain attendance concurrency, tenant isolation, and the notification outbox without notes, you are ready for the backend portion of the defense.*
