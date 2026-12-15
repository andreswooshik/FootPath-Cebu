# FootPath Cebu interface redesign

15 December 2026 · `feature/app-wide-ui-ux-redesign` · Implementation from `7a262aa` through `5124cc4`

## 1. Screens redesigned

| Area | Changes |
| --- | --- |
| Access and recovery | Sign-in with an original Cebu pitch illustration, session restoration and recovery, club registration, password changes, privacy PIN and the notification inbox |
| Shared role experiences | Coach, coordinator, player and guardian dashboards, navigation, profiles, progress, history and account actions |
| Club management | People search, member details, operations guidance, invitations and member and player registration |
| Training and competition | Scheduling, session lists, attendance entry, history, sync and recovery, match entry, performance and ratings, tournament status tabs and squad selection |
| Player records | Growth and statistics, eligibility and injury history, disputes and follow-up actions |
| Django | Public and signed-in portal layouts, login, coordinator dashboard, player, coach and guardian directories, tournament schedules, fixtures, results and club review in the admin |

Of 56 Flutter files in `presentation/screens`, 44 changed directly. The other 12 use the existing screen implementations with shared styling or navigation. The legacy Django console received a palette update only. No console route was added.

## 2. Major usability changes

- Keep the current destination and roster query when switching between phone and tablet layouts. Clear a search without reopening the directory.
- Keep PIN confirmation and sign-in recovery actions reachable. Distinguish unread notifications and show meaningful empty states.
- Make upcoming and past sessions consistent across roles. Show the actual session count and let attendance actions wrap.
- Direct coordinators to People for account creation and to Guardians in the web portal for linking players. Clarify fixture dates, scoring and review actions.

## 3. Reusable components

- `RoleBar` and `RoleRail` present role-specific destinations in the same order across screen sizes.
- `PitchPanel` and `DashboardColumns` organize summaries and records. `DirectorySearch` shares the search and clear controls.
- `ScheduleTabs` and `LoadMoreSessions` share training controls. The `ContentColumn` extension constrains forms, reading areas and action bars.
- Django templates share `_icon.html` and `_tournament_state.html` for portal icons and tournament status.

## 4. Design system

Forest green anchors the brand, teal marks actions and lime highlights selected details. Light surfaces, fine borders and a consistent type hierarchy separate headings, labels and records. Shared theme styles cover cards, fields, buttons, dialogs, tabs and status feedback. Flutter uses 16 logical pixels for gutters and 24 for section gaps. The web portal and admin use the same visual direction.

## 5. Responsive behavior

Forms have a maximum width of 640 logical pixels and reading areas use 760. The navigation rail starts at 720 where enabled and scrolls in short windows. Member details stack when labels and values need more space. Tournament tabs scroll at narrow widths or enlarged text sizes. Portal roster tables reflow on phones.

## 6. Accessibility

Themed action buttons have a minimum height of 48 logical pixels. Loading and recovery states use live regions. Selected filters expose their state to assistive technology. Password and search controls have explicit labels. The portal supports keyboard switching between account tabs, restores focus after closing the drawer and excludes hidden drawer controls from keyboard navigation.

## 7. Files modified

The [file inventory](#file-inventory) lists all 95 implementation and test files relative to the repository root, including the rebuilt portal stylesheet and new SVG asset. The only package manifest change registers the asset. Authentication rules, Riverpod providers, API contracts, routes and database schemas are unchanged.

## 8. Verification

| Check | Result |
| --- | --- |
| Dart formatting and Flutter analysis | 73 Dart files checked, no formatting changes required. `flutter analyze --no-pub` found no issues. |
| Flutter tests | All 488 tests passed with `flutter test --no-pub --concurrency=4`. |
| Django tests | 533 tests on the test database, 524 passed and 9 skipped. |
| Portal browser checks | Rendered 13 Django pages with synthetic data in Chrome at 320, 390, 768, 1024 and 1366 pixels. No horizontal overflow detected across the 65 combinations. |
| Portal interactions | Checked search and combined filters, password visibility, keyboard account tabs, PIN reset cancellation, player selection and drawer focus after resize and Escape. |
| Text contrast | The six Flutter status chip color pairs measured 5.23:1 to 8.12:1. White against the primary and secondary colors measured 6.42:1 and 12.15:1. These checks cover theme values only. |
| Android | `flutter build apk --debug --no-pub` succeeded. Verified the APK checksum, bundled SVG, session and operations text and the embedded tournament tab source. |

The Flutter tests include staff tab navigation, preserving search through resize, tournament tab access at doubled text size and session recovery in a 568 × 320 landscape viewport.

## 9. Remaining verification

- Run the app on physical Android and iOS devices. Check TalkBack and VoiceOver, real keyboard insets, push notifications and sign-in against a staging Firebase project. No iOS build or live account testing was performed.
- The browser checks used local rendered fixtures. Verify authenticated submissions and role permissions in a deployed staging environment before release.
- Review the Flutter build warning for `firebase_auth` and `firebase_core` before upgrading Flutter. These plugin versions still apply the Kotlin Gradle Plugin. Dependency versions were left unchanged.

## File inventory

### `backend/accounts/static/footpath/`

- [`admin.css`](../backend/accounts/static/footpath/admin.css)

### `backend/accounts/templates/accounts/admin/`

- [`index.html`](../backend/accounts/templates/accounts/admin/index.html)

### `backend/accounts/templates/admin/accounts/club/`

- [`review_confirmation.html`](../backend/accounts/templates/admin/accounts/club/review_confirmation.html)

### `backend/console/static/console/`

- [`console.css`](../backend/console/static/console/console.css)

### `backend/portal/static/portal/`

- [`portal.css`](../backend/portal/static/portal/portal.css)
- [`portal.js`](../backend/portal/static/portal/portal.js)
- [`tailwind.css`](../backend/portal/static/portal/tailwind.css)

### `backend/portal/templates/portal/`

- [`_icon.html`](../backend/portal/templates/portal/_icon.html)
- [`_tournament_state.html`](../backend/portal/templates/portal/_tournament_state.html)
- [`base.html`](../backend/portal/templates/portal/base.html)
- [`coaches.html`](../backend/portal/templates/portal/coaches.html)
- [`dashboard.html`](../backend/portal/templates/portal/dashboard.html)
- [`guardians.html`](../backend/portal/templates/portal/guardians.html)
- [`login.html`](../backend/portal/templates/portal/login.html)
- [`players.html`](../backend/portal/templates/portal/players.html)
- [`public_base.html`](../backend/portal/templates/portal/public_base.html)
- [`tournament_fixture_form.html`](../backend/portal/templates/portal/tournament_fixture_form.html)
- [`tournament_fixture_result.html`](../backend/portal/templates/portal/tournament_fixture_result.html)
- [`tournament_schedule_detail.html`](../backend/portal/templates/portal/tournament_schedule_detail.html)
- [`tournament_schedules.html`](../backend/portal/templates/portal/tournament_schedules.html)

### `footpath_cebu/assets/`

- [`cebu_pitch.svg`](../footpath_cebu/assets/cebu_pitch.svg)

### `footpath_cebu/lib/presentation/screens/`

- [`attendance_history_screen.dart`](../footpath_cebu/lib/presentation/screens/attendance_history_screen.dart)
- [`attendance_recovery_screen.dart`](../footpath_cebu/lib/presentation/screens/attendance_recovery_screen.dart)
- [`attendance_sync_screen.dart`](../footpath_cebu/lib/presentation/screens/attendance_sync_screen.dart)
- [`change_password_screen.dart`](../footpath_cebu/lib/presentation/screens/change_password_screen.dart)
- [`club_registration_screen.dart`](../footpath_cebu/lib/presentation/screens/club_registration_screen.dart)
- [`coach_dashboard_screen.dart`](../footpath_cebu/lib/presentation/screens/coach_dashboard_screen.dart)
- [`coach_matches_screen.dart`](../footpath_cebu/lib/presentation/screens/coach_matches_screen.dart)
- [`coach_profile_screen.dart`](../footpath_cebu/lib/presentation/screens/coach_profile_screen.dart)
- [`coach_progress_screen.dart`](../footpath_cebu/lib/presentation/screens/coach_progress_screen.dart)
- [`coordinator_dashboard_screen.dart`](../footpath_cebu/lib/presentation/screens/coordinator_dashboard_screen.dart)
- [`coordinator_invite_screen.dart`](../footpath_cebu/lib/presentation/screens/coordinator_invite_screen.dart)
- [`coordinator_member_registration_flow.dart`](../footpath_cebu/lib/presentation/screens/coordinator_member_registration_flow.dart)
- [`coordinator_operations_screen.dart`](../footpath_cebu/lib/presentation/screens/coordinator_operations_screen.dart)
- [`coordinator_people_screen.dart`](../footpath_cebu/lib/presentation/screens/coordinator_people_screen.dart)
- [`coordinator_person_details_screen.dart`](../footpath_cebu/lib/presentation/screens/coordinator_person_details_screen.dart)
- [`coordinator_player_registration_flow.dart`](../footpath_cebu/lib/presentation/screens/coordinator_player_registration_flow.dart)
- [`dispute_list_screen.dart`](../footpath_cebu/lib/presentation/screens/dispute_list_screen.dart)
- [`edit_football_match_screen.dart`](../footpath_cebu/lib/presentation/screens/edit_football_match_screen.dart)
- [`edit_match_performance_screen.dart`](../footpath_cebu/lib/presentation/screens/edit_match_performance_screen.dart)
- [`edit_match_rating_screen.dart`](../footpath_cebu/lib/presentation/screens/edit_match_rating_screen.dart)
- [`edit_performance_data_screen.dart`](../footpath_cebu/lib/presentation/screens/edit_performance_data_screen.dart)
- [`eligibility_history_screen.dart`](../footpath_cebu/lib/presentation/screens/eligibility_history_screen.dart)
- [`flag_dispute_screen.dart`](../footpath_cebu/lib/presentation/screens/flag_dispute_screen.dart)
- [`guardian_dashboard_screen.dart`](../footpath_cebu/lib/presentation/screens/guardian_dashboard_screen.dart)
- [`home_screen.dart`](../footpath_cebu/lib/presentation/screens/home_screen.dart)
- [`injury_history_screen.dart`](../footpath_cebu/lib/presentation/screens/injury_history_screen.dart)
- [`log_attendance_components.dart`](../footpath_cebu/lib/presentation/screens/log_attendance_components.dart)
- [`log_attendance_screen.dart`](../footpath_cebu/lib/presentation/screens/log_attendance_screen.dart)
- [`login_screen.dart`](../footpath_cebu/lib/presentation/screens/login_screen.dart)
- [`notification_inbox_screen.dart`](../footpath_cebu/lib/presentation/screens/notification_inbox_screen.dart)
- [`player_dashboard_screen.dart`](../footpath_cebu/lib/presentation/screens/player_dashboard_screen.dart)
- [`player_growth_screen.dart`](../footpath_cebu/lib/presentation/screens/player_growth_screen.dart)
- [`player_growth_tab.dart`](../footpath_cebu/lib/presentation/screens/player_growth_tab.dart)
- [`player_privacy_pin_screen.dart`](../footpath_cebu/lib/presentation/screens/player_privacy_pin_screen.dart)
- [`player_profile_screen.dart`](../footpath_cebu/lib/presentation/screens/player_profile_screen.dart)
- [`player_stats_screen.dart`](../footpath_cebu/lib/presentation/screens/player_stats_screen.dart)
- [`profile_tab_screen.dart`](../footpath_cebu/lib/presentation/screens/profile_tab_screen.dart)
- [`progress_screen.dart`](../footpath_cebu/lib/presentation/screens/progress_screen.dart)
- [`schedule_session_screen.dart`](../footpath_cebu/lib/presentation/screens/schedule_session_screen.dart)
- [`schedule_tab_screen.dart`](../footpath_cebu/lib/presentation/screens/schedule_tab_screen.dart)
- [`session_bootstrap_screen.dart`](../footpath_cebu/lib/presentation/screens/session_bootstrap_screen.dart)
- [`tournament_schedule_screen.dart`](../footpath_cebu/lib/presentation/screens/tournament_schedule_screen.dart)
- [`tournament_squad_screen.dart`](../footpath_cebu/lib/presentation/screens/tournament_squad_screen.dart)
- [`training_schedule_screen.dart`](../footpath_cebu/lib/presentation/screens/training_schedule_screen.dart)

### `footpath_cebu/lib/presentation/theme/`

- [`app_theme.dart`](../footpath_cebu/lib/presentation/theme/app_theme.dart)

### `footpath_cebu/lib/presentation/widgets/`

- [`adaptive_form_modal.dart`](../footpath_cebu/lib/presentation/widgets/adaptive_form_modal.dart)
- [`app_status_chip.dart`](../footpath_cebu/lib/presentation/widgets/app_status_chip.dart)
- [`attendance_status_chip.dart`](../footpath_cebu/lib/presentation/widgets/attendance_status_chip.dart)
- [`coach_bottom_nav.dart`](../footpath_cebu/lib/presentation/widgets/coach_bottom_nav.dart)
- [`coordinator_navigation.dart`](../footpath_cebu/lib/presentation/widgets/coordinator_navigation.dart)
- [`dashboard_layout.dart`](../footpath_cebu/lib/presentation/widgets/dashboard_layout.dart)
- [`dashboard_states.dart`](../footpath_cebu/lib/presentation/widgets/dashboard_states.dart)
- [`directory_search.dart`](../footpath_cebu/lib/presentation/widgets/directory_search.dart)
- [`eligibility_badge.dart`](../footpath_cebu/lib/presentation/widgets/eligibility_badge.dart)
- [`mini_player_card.dart`](../footpath_cebu/lib/presentation/widgets/mini_player_card.dart)
- [`player_privacy_gate.dart`](../footpath_cebu/lib/presentation/widgets/player_privacy_gate.dart)
- [`portal_bottom_nav.dart`](../footpath_cebu/lib/presentation/widgets/portal_bottom_nav.dart)
- [`portal_shell.dart`](../footpath_cebu/lib/presentation/widgets/portal_shell.dart)
- [`privacy_pin_ui.dart`](../footpath_cebu/lib/presentation/widgets/privacy_pin_ui.dart)
- [`registration_forms.dart`](../footpath_cebu/lib/presentation/widgets/registration_forms.dart)
- [`responsive_content.dart`](../footpath_cebu/lib/presentation/widgets/responsive_content.dart)
- [`role_navigation.dart`](../footpath_cebu/lib/presentation/widgets/role_navigation.dart)
- [`schedule_controls.dart`](../footpath_cebu/lib/presentation/widgets/schedule_controls.dart)
- [`stat_tile.dart`](../footpath_cebu/lib/presentation/widgets/stat_tile.dart)
- [`team_overview_card.dart`](../footpath_cebu/lib/presentation/widgets/team_overview_card.dart)
- [`tear_away_date.dart`](../footpath_cebu/lib/presentation/widgets/tear_away_date.dart)
- [`training_session_card.dart`](../footpath_cebu/lib/presentation/widgets/training_session_card.dart)

### `footpath_cebu/`

- [`pubspec.yaml`](../footpath_cebu/pubspec.yaml)

### `footpath_cebu/test/screens/`

- [`coach_dashboard_screen_test.dart`](../footpath_cebu/test/screens/coach_dashboard_screen_test.dart)
- [`match_statistics_screen_test.dart`](../footpath_cebu/test/screens/match_statistics_screen_test.dart)
- [`player_growth_screen_test.dart`](../footpath_cebu/test/screens/player_growth_screen_test.dart)
- [`tournament_management_screen_test.dart`](../footpath_cebu/test/screens/tournament_management_screen_test.dart)

### `footpath_cebu/test/`

- [`widget_test.dart`](../footpath_cebu/test/widget_test.dart)

### `footpath_cebu/test/widgets/`

- [`role_layout_test.dart`](../footpath_cebu/test/widgets/role_layout_test.dart)
