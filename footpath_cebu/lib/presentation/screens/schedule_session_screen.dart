import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'package:footpath_cebu/presentation/widgets/responsive_content.dart';
import 'package:footpath_cebu/core/theme/app_motion.dart';
import 'package:footpath_cebu/domain/entities/age_tier.dart';
import 'package:footpath_cebu/domain/entities/training_session.dart';
import 'package:footpath_cebu/presentation/providers/age_tier_providers.dart';
import 'package:footpath_cebu/presentation/providers/error_text.dart';
import 'package:footpath_cebu/presentation/providers/training_schedule_providers.dart';

/// Coach Portal — the Schedule New Session form, doubling as the edit form
/// when [existing] is set (fields arrive prefilled and submit saves changes
/// instead of creating).
///
/// Collects the session details and hands a draft [TrainingSession] to
/// [ScheduleSessionController]. On success it pops back to the schedule,
/// which refreshes by itself (the controller invalidates the schedule
/// provider).
class ScheduleSessionScreen extends ConsumerStatefulWidget {
  const ScheduleSessionScreen({super.key, this.existing, this.recentSessions});

  /// When set, the form edits this session instead of creating a new one.
  final TrainingSession? existing;
  final List<TrainingSession>? recentSessions;

  /// Creates the mutable state used by this view.
  @override
  ConsumerState<ScheduleSessionScreen> createState() =>
      _ScheduleSessionScreenState();
}

class _ScheduleSessionScreenState extends ConsumerState<ScheduleSessionScreen> {
  late final _titleController = TextEditingController(
    text: widget.existing?.title ?? '',
  );
  late final _locationController = TextEditingController(
    text: widget.existing?.location ?? '',
  );
  late final _objectivesController = TextEditingController(
    text: widget.existing?.sessionObjectives ?? '',
  );
  late final _equipmentController = TextEditingController(
    text: widget.existing?.equipmentRequirements ?? '',
  );
  late final _instructionsController = TextEditingController(
    text: widget.existing?.coachInstructions ?? '',
  );

  late DateTime? _date = widget.existing?.date;
  // Times are kept as display strings on the wire ("04:30 PM"), so an edit
  // keeps the original string until the coach re-picks; only a fresh pick
  // produces a TimeOfDay to format.
  late TimeOfDay? _startTime;
  late TimeOfDay? _endTime;
  late SessionFocus _focus = widget.existing?.focus ?? SessionFocus.technical;
  late final Set<SessionFocus> _additionalFocuses = {
    ...?widget.existing?.additionalFocuses,
  };
  String? _formError;
  final Map<String, String> _fieldErrors = {};

  /// Initializes the local state when this view first enters the widget tree.
  @override
  void initState() {
    super.initState();
    _startTime = _parseTime(widget.existing?.startTime);
    _endTime = _parseTime(widget.existing?.endTime);
  }

  bool get _isEditing => widget.existing != null;

  /// Tiers the session is for. Starts empty so the coach must choose — a
  /// pre-selected tier is how sessions end up silently assigned to the wrong
  /// players. (When editing, the session's current tiers carry over.)
  late final Set<AgeTier> _tiers = {...?widget.existing?.ageTiers};

  bool get _allTiersSelected => _tiers.length == AgeTier.values.length;

  /// Adds or removes an age tier from the session audience.
  void _toggleTier(AgeTier tier) {
    setState(() {
      _formError = null;
      if (!_tiers.remove(tier)) _tiers.add(tier);
    });
  }

  /// Selects all age tiers, or clears them when all are already selected.
  void _toggleAllTiers() {
    setState(() {
      _formError = null;
      if (_allTiersSelected) {
        _tiers.clear();
      } else {
        _tiers.addAll(AgeTier.values);
      }
    });
  }

  /// Releases resources owned by this view when it leaves the widget tree.
  @override
  void dispose() {
    _titleController.dispose();
    _locationController.dispose();
    _objectivesController.dispose();
    _equipmentController.dispose();
    _instructionsController.dispose();
    super.dispose();
  }

  /// Chooses the training session date.
  Future<void> _pickDate() async {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    // Editing a past session must not crash the picker (initialDate would be
    // before firstDate) — widen the range back to the session's own date.
    final first = (_date != null && _date!.isBefore(today)) ? _date! : today;
    final picked = await showDatePicker(
      context: context,
      initialDate: _date ?? today,
      firstDate: first,
      lastDate: DateTime(now.year + 2),
    );
    if (picked != null) {
      setState(() {
        _date = picked;
        _formError = null;
        _fieldErrors.remove('date');
      });
    }
  }

  /// Chooses the session start or end time.
  Future<void> _pickTime({required bool isStart}) async {
    final picked = await showTimePicker(
      context: context,
      initialTime: (isStart ? _startTime : _endTime) ?? TimeOfDay.now(),
    );
    if (picked != null) {
      setState(() {
        isStart ? _startTime = picked : _endTime = picked;
        _formError = null;
        _fieldErrors.remove(isStart ? 'start' : 'end');
      });
    }
  }

  /// Clears stale validation feedback after the form changes.
  void _clearFormError() {
    if (_formError != null || _fieldErrors.isNotEmpty) {
      setState(() {
        _formError = null;
        _fieldErrors.clear();
      });
    }
  }

  /// Returns the validation message for a specific schedule field.
  String? _errorFor(String field) => _fieldErrors[field];

  int? get _durationMinutes {
    if (_startTime == null || _endTime == null) return null;
    final start = _startTime!.hour * 60 + _startTime!.minute;
    final end = _endTime!.hour * 60 + _endTime!.minute;
    return end > start ? end - start : null;
  }

  String get _tierKey =>
      AgeTier.values.where(_tiers.contains).map((tier) => tier.wire).join('|');

  /// Sets the session end time from the selected duration.
  void _applyDuration(int minutes) {
    if (_startTime == null) return;
    final total = _startTime!.hour * 60 + _startTime!.minute + minutes;
    setState(
      () => _endTime = TimeOfDay(hour: (total ~/ 60) % 24, minute: total % 60),
    );
  }

  /// Validates session details and confirms the draft before saving.
  Future<void> _submit() async {
    final title = _titleController.text.trim();
    final location = _locationController.text.trim();
    final startLabel =
        _startTime?.format(context) ?? widget.existing?.startTime;
    final endLabel = _endTime?.format(context) ?? widget.existing?.endTime;
    final errors = <String, String>{};
    if (title.isEmpty) errors['title'] = 'Session title is required.';
    if (_date == null) errors['date'] = 'Date is required.';
    if (startLabel == null || startLabel.isEmpty) {
      errors['start'] = 'Start time is required.';
    }
    if (endLabel == null || endLabel.isEmpty) {
      errors['end'] = 'End time is required.';
    }
    if (location.isEmpty) errors['location'] = 'Location is required.';
    if (errors.isNotEmpty) {
      setState(() {
        _fieldErrors
          ..clear()
          ..addAll(errors);
        _formError =
            'Complete the required fields before reviewing this session.';
      });
      return;
    }
    if (_tiers.isEmpty) {
      setState(() {
        _fieldErrors['tiers'] = 'Select at least one age tier.';
        _formError = 'Pick at least one age tier for this session.';
      });
      return;
    }
    if (_durationMinutes == null) {
      setState(() {
        _fieldErrors['end'] = 'End time must be later than start time.';
        _formError = 'End time must be later than start time.';
      });
      return;
    }
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    if (_date!.isBefore(today) && !_isEditing) {
      setState(() {
        _fieldErrors['date'] = 'The session date cannot be in the past.';
        _formError = 'The session date cannot be in the past.';
      });
      return;
    }

    final draft = TrainingSession(
      id: widget.existing?.id ?? '',
      title: title,
      ageTiers: Set.of(_tiers),
      date: _date!,
      startTime: startLabel!,
      endTime: endLabel!,
      location: location,
      focus: _focus,
      attendeeCount: widget.existing?.attendeeCount ?? 0,
      additionalFocuses: Set.of(_additionalFocuses),
      sessionObjectives: _objectivesController.text.trim(),
      equipmentRequirements: _equipmentController.text.trim(),
      coachInstructions: _instructionsController.text.trim(),
    );

    final confirmed = await _confirmDraft(draft);
    if (!confirmed || !mounted) return;

    final controller = ref.read(scheduleSessionControllerProvider.notifier);
    final ok = _isEditing
        ? await controller.saveChanges(draft)
        : await controller.submit(draft);
    if (!mounted) return;
    if (ok) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            _isEditing ? '"$title" updated.' : '"$title" scheduled.',
          ),
        ),
      );
      Navigator.of(context).pop(true);
    } else {
      final error = ref.read(scheduleSessionControllerProvider).error;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            friendlyErrorMessage(
              error,
              _isEditing
                  ? 'Could not save the changes. Please try again.'
                  : 'Could not schedule the session. Please try again.',
            ),
          ),
        ),
      );
    }
  }

  /// Shows a session summary for confirmation before submission.
  Future<bool> _confirmDraft(TrainingSession draft) async {
    final eligible = ref.read(eligiblePlayerCountProvider(_tierKey)).value;
    return await showDialog<bool>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: Text(_isEditing ? 'Review Changes' : 'Review Session'),
            content: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _ReviewLine('Session title', draft.title),
                  _ReviewLine('Date', _formatDate(draft.date)),
                  _ReviewLine('Time', '${draft.startTime} - ${draft.endTime}'),
                  _ReviewLine(
                    'Duration',
                    _durationMinutes == null
                        ? 'Unavailable'
                        : _durationLabel(_durationMinutes!),
                  ),
                  _ReviewLine('Location', draft.location),
                  _ReviewLine('Age Tiers', draft.tiersLabel),
                  _ReviewLine(
                    'Eligible players',
                    eligible == null
                        ? 'Will be checked by the server'
                        : '$eligible',
                  ),
                  _ReviewLine('Primary focus', draft.focus.label),
                  _ReviewLine(
                    'Additional focuses',
                    draft.additionalFocuses.isEmpty
                        ? 'None'
                        : draft.additionalFocuses
                              .map((f) => f.label)
                              .join(', '),
                  ),
                  _ReviewLine('Session objectives', draft.sessionObjectives),
                  _ReviewLine(
                    'Equipment requirements',
                    draft.equipmentRequirements,
                  ),
                  _ReviewLine('Coach instructions', draft.coachInstructions),
                  const SizedBox(height: 8),
                  const Text(
                    'Conflict check: final validation runs again during save.',
                  ),
                ],
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(dialogContext, false),
                child: const Text('Back'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(dialogContext, true),
                child: Text(_isEditing ? 'Confirm Changes' : 'Confirm Session'),
              ),
            ],
          ),
        ) ??
        false;
  }

  /// Builds the schedule session screen view.
  @override
  Widget build(BuildContext context) {
    final isSaving = ref.watch(scheduleSessionControllerProvider).isLoading;
    return Scaffold(
      appBar: AppBar(
        title: Text(_isEditing ? 'Edit session' : 'Schedule session'),
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 760),
          child: ListView(
            keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
            padding: const EdgeInsets.all(16),
            children: [
              Text(
                'Session details',
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: 2),
              Text(
                _isEditing
                    ? 'Change the details — players and guardians are notified.'
                    : 'Plan a new training session for your squad.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: 20),
              if (_formError != null) ...[
                _FormErrorBanner(message: _formError!),
                const SizedBox(height: 16),
              ],

              const _FieldLabel('Session Title *'),
              TextField(
                controller: _titleController,
                textCapitalization: TextCapitalization.words,
                textInputAction: TextInputAction.next,
                onChanged: (_) => _clearFormError(),
                decoration: _fieldDecoration(
                  hint: 'e.g. Tactical Workshop',
                  suffix: const Icon(Icons.edit_outlined, size: 18),
                ).copyWith(errorText: _errorFor('title')),
              ),
              _RecentSuggestions(
                kind: 'title',
                sessions: widget.recentSessions ?? const [],
                onSelected: (value) => _titleController.text = value,
              ),
              const SizedBox(height: 18),

              const _FieldLabel('Date *'),
              _PickerField(
                text: _date == null ? 'Select a date' : _formatDate(_date!),
                placeholder: _date == null,
                icon: Icons.calendar_today_outlined,
                errorText: _errorFor('date'),
                onTap: _pickDate,
              ),
              const SizedBox(height: 18),

              LayoutBuilder(
                builder: (context, constraints) {
                  final start = _TimeField(
                    label: 'Start Time',
                    text:
                        _startTime?.format(context) ??
                        widget.existing?.startTime ??
                        'Start',
                    placeholder: _startTime == null && widget.existing == null,
                    errorText: _errorFor('start'),
                    onTap: () => _pickTime(isStart: true),
                  );
                  final end = _TimeField(
                    label: 'End Time',
                    text:
                        _endTime?.format(context) ??
                        widget.existing?.endTime ??
                        'End',
                    placeholder: _endTime == null && widget.existing == null,
                    errorText: _errorFor('end'),
                    onTap: () => _pickTime(isStart: false),
                  );
                  if (constraints.maxWidth < 520) {
                    return Column(
                      key: const Key('session-time-fields-stacked'),
                      children: [start, const SizedBox(height: 18), end],
                    );
                  }
                  return Row(
                    key: const Key('session-time-fields-inline'),
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(child: start),
                      const SizedBox(width: 12),
                      Expanded(child: end),
                    ],
                  );
                },
              ),
              if (_durationMinutes != null) ...[
                const SizedBox(height: 8),
                Text('Duration: ${_durationLabel(_durationMinutes!)}'),
              ],
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                children: [60, 90, 120]
                    .map(
                      (minutes) => OutlinedButton(
                        onPressed: _startTime == null
                            ? null
                            : () => _applyDuration(minutes),
                        child: Text('$minutes min'),
                      ),
                    )
                    .toList(),
              ),
              const SizedBox(height: 18),

              const _FieldLabel('Location *'),
              TextField(
                controller: _locationController,
                textCapitalization: TextCapitalization.words,
                textInputAction: TextInputAction.done,
                onChanged: (_) => _clearFormError(),
                onSubmitted: (_) => isSaving ? null : _submit(),
                decoration: _fieldDecoration(
                  hint: 'e.g. USJ-R Basak Pitch',
                  suffix: const Icon(Icons.location_on_outlined, size: 18),
                ).copyWith(errorText: _errorFor('location')),
              ),
              _RecentSuggestions(
                kind: 'location',
                sessions: widget.recentSessions ?? const [],
                onSelected: (value) => _locationController.text = value,
              ),
              const SizedBox(height: 18),

              const _FieldLabel('Age Tiers *'),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  FilterChip(
                    label: const Text('All Tiers'),
                    selected: _allTiersSelected,
                    onSelected: (_) => _toggleAllTiers(),
                  ),
                  for (final tier in AgeTier.values)
                    FilterChip(
                      label: Text(
                        '${tier.label} · '
                        '${tierAgeLabel(tier, ref.watch(ageTierBandsProvider).value)}',
                      ),
                      selected: _tiers.contains(tier),
                      onSelected: (_) => _toggleTier(tier),
                    ),
                ],
              ),
              const SizedBox(height: 8),
              _TierSelectionHint(tiers: _tiers),
              if (_errorFor('tiers') != null)
                Text(
                  _errorFor('tiers')!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              const SizedBox(height: 6),
              _EligiblePlayerCount(tierKey: _tierKey),
              const SizedBox(height: 18),

              const _FieldLabel('Primary Focus *'),
              Wrap(
                spacing: 10,
                children: [
                  for (final focus in SessionFocus.values)
                    ChoiceChip(
                      label: Text(focus.label),
                      selected: _focus == focus,
                      onSelected: (_) => setState(() => _focus = focus),
                    ),
                ],
              ),
              const SizedBox(height: 12),
              const _FieldLabel('Additional Focuses'),
              Wrap(
                spacing: 8,
                children: [
                  for (final focus in SessionFocus.values.where(
                    (f) => f != _focus,
                  ))
                    FilterChip(
                      label: Text(focus.label),
                      selected: _additionalFocuses.contains(focus),
                      onSelected: (selected) => setState(() {
                        selected
                            ? _additionalFocuses.add(focus)
                            : _additionalFocuses.remove(focus);
                      }),
                    ),
                ],
              ),
              const SizedBox(height: 24),

              const _FieldLabel('Session Objectives'),
              TextField(
                controller: _objectivesController,
                maxLength: 2000,
                maxLines: 3,
                decoration: _fieldDecoration(
                  hint: 'What should players achieve?',
                ),
              ),
              const SizedBox(height: 12),
              const _FieldLabel('Equipment Requirements'),
              TextField(
                controller: _equipmentController,
                maxLength: 2000,
                maxLines: 3,
                decoration: _fieldDecoration(
                  hint: 'Equipment needed for this session',
                ),
              ),
              const SizedBox(height: 12),
              const _FieldLabel('Coach Instructions'),
              TextField(
                controller: _instructionsController,
                maxLength: 2000,
                maxLines: 3,
                decoration: _fieldDecoration(
                  hint: 'Notes for the coaching team',
                ),
              ),
              const SizedBox(height: 24),

              const SizedBox(height: 20),
            ],
          ),
        ),
      ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(16, 8, 16, 16),
        child: FilledButton.icon(
          onPressed: isSaving ? null : _submit,
          icon: isSaving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.event_available),
          label: Text(
            isSaving
                ? 'Saving…'
                : (_isEditing ? 'Save Changes' : 'Schedule Session'),
          ),
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
        ),
      ).inActionBar(),
    ).animateScreenEntrance();
  }
}

/// Applies the shared appearance to schedule form input fields.
InputDecoration _fieldDecoration({required String hint, Widget? suffix}) {
  return InputDecoration(
    hintText: hint,
    isDense: true,
    suffixIcon: suffix,
    border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
  );
}

const _months = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

/// Formats a date for display in this feature.
String _formatDate(DateTime d) => '${_months[d.month - 1]} ${d.day}, ${d.year}';

/// Parses a 12-hour AM/PM time; returns null when the stored text is invalid.
TimeOfDay? _parseTime(String? value) {
  final match = RegExp(
    r'^(0?[1-9]|1[0-2]):([0-5][0-9])\s*(AM|PM)$',
    caseSensitive: false,
  ).firstMatch((value ?? '').trim());
  if (match == null) return null;
  final hour = int.parse(match.group(1)!);
  final minute = int.parse(match.group(2)!);
  final period = match.group(3)!.toUpperCase();
  return TimeOfDay(hour: hour % 12 + (period == 'PM' ? 12 : 0), minute: minute);
}

/// Formats a session duration as a readable label.
String _durationLabel(int minutes) {
  final hours = minutes ~/ 60;
  final remainder = minutes % 60;
  return [
    if (hours > 0) '$hours hr${hours == 1 ? '' : 's'}',
    if (remainder > 0) '$remainder min',
  ].join(' ');
}

class _EligiblePlayerCount extends ConsumerWidget {
  const _EligiblePlayerCount({required this.tierKey});
  final String tierKey;

  /// Builds the eligible player count view.
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (tierKey.isEmpty) {
      return const Text(
        'No players are eligible until you select an age tier.',
      );
    }
    return ref
        .watch(eligiblePlayerCountProvider(tierKey))
        .when(
          loading: () => const Text('Checking eligible players...'),
          error: (_, _) => const Text('Eligible-player count unavailable.'),
          data: (count) => Text(
            count == 0
                ? 'No players are eligible for this session.'
                : '$count ${count == 1 ? 'player is' : 'players are'} eligible for this session.',
          ),
        );
  }
}

class _ReviewLine extends StatelessWidget {
  const _ReviewLine(this.label, this.value);
  final String label;
  final String value;

  /// Builds the review line view.
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 6),
    child: Text('$label: ${value.isEmpty ? 'None' : value}'),
  );
}

class _RecentSuggestions extends StatelessWidget {
  const _RecentSuggestions({
    required this.kind,
    required this.sessions,
    required this.onSelected,
  });
  final String kind;
  final List<TrainingSession> sessions;
  final ValueChanged<String> onSelected;

  /// Builds the recent suggestions view.
  @override
  Widget build(BuildContext context) {
    final values = <String>{};
    for (final session in sessions) {
      final value = kind == 'title' ? session.title : session.location;
      final normalized = value.trim().toLowerCase();
      if (normalized.isNotEmpty && !values.contains(normalized)) {
        values.add(normalized);
      }
    }
    final suggestions = sessions
        .map((session) => kind == 'title' ? session.title : session.location)
        .where((value) => value.trim().isNotEmpty)
        .fold<List<String>>([], (result, value) {
          if (!result.any(
            (item) => item.toLowerCase() == value.toLowerCase(),
          )) {
            result.add(value);
          }
          return result;
        })
        .take(5)
        .toList(growable: false);
    if (suggestions.isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: 6),
      child: Wrap(
        spacing: 6,
        children: [
          for (final suggestion in suggestions)
            ActionChip(
              label: Text(suggestion),
              onPressed: () => onSelected(suggestion),
            ),
        ],
      ),
    );
  }
}

/// Confirms in words who the session will reach, under the tier chips. The
/// tiers gate which players can be marked present, so a wrong pick is only
/// caught later at the attendance screen — this states the consequence while
/// the coach is still looking at the control.
class _TierSelectionHint extends StatelessWidget {
  const _TierSelectionHint({required this.tiers});

  final Set<AgeTier> tiers;

  /// Builds the tier selection hint view.
  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final empty = tiers.isEmpty;

    final String message;
    if (empty) {
      message = 'Pick at least one tier — this decides who can attend.';
    } else if (tiers.length == AgeTier.values.length) {
      message = 'Open to every player in the academy.';
    } else {
      final names = AgeTier.values
          .where(tiers.contains)
          .map((t) => t.label)
          .join(' and ');
      message = 'Only $names players can be marked present.';
    }

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(
          empty ? Icons.error_outline : Icons.info_outline,
          size: 14,
          color: empty ? cs.error : cs.onSurfaceVariant,
        ),
        const SizedBox(width: 6),
        Expanded(
          child: Text(
            message,
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
              color: empty ? cs.error : cs.onSurfaceVariant,
            ),
          ),
        ),
      ],
    );
  }
}

/// An uppercase section label above a form field.
class _FieldLabel extends StatelessWidget {
  const _FieldLabel(this.text);

  final String text;

  /// Builds the field label view.
  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Text(
        text.toUpperCase(),
        style: Theme.of(context).textTheme.labelSmall?.copyWith(
          letterSpacing: 0.6,
          fontWeight: FontWeight.w700,
          color: Theme.of(context).colorScheme.onSurfaceVariant,
        ),
      ),
    );
  }
}

/// A read-only, tappable field that opens a picker (date or time).
class _PickerField extends StatelessWidget {
  const _PickerField({
    required this.text,
    required this.placeholder,
    required this.icon,
    this.errorText,
    required this.onTap,
  });

  final String text;
  final bool placeholder;
  final IconData icon;
  final String? errorText;
  final VoidCallback onTap;

  /// Builds the picker field view.
  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: onTap,
      child: InputDecorator(
        decoration: InputDecoration(
          isDense: true,
          suffixIcon: Icon(icon, size: 18),
          errorText: errorText,
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
        ),
        child: Text(
          text,
          style: TextStyle(
            color: placeholder ? cs.onSurfaceVariant : cs.onSurface,
          ),
        ),
      ),
    );
  }
}

class _TimeField extends StatelessWidget {
  const _TimeField({
    required this.label,
    required this.text,
    required this.placeholder,
    this.errorText,
    required this.onTap,
  });

  final String label;
  final String text;
  final bool placeholder;
  final String? errorText;
  final VoidCallback onTap;

  /// Builds the time field view.
  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _FieldLabel(label),
        _PickerField(
          text: text,
          placeholder: placeholder,
          icon: Icons.schedule,
          errorText: errorText,
          onTap: onTap,
        ),
      ],
    );
  }
}

class _FormErrorBanner extends StatelessWidget {
  const _FormErrorBanner({required this.message});

  final String message;

  /// Builds the form error banner view.
  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Semantics(
      liveRegion: true,
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: colors.errorContainer,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.error_outline, color: colors.onErrorContainer),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                message,
                style: TextStyle(
                  color: colors.onErrorContainer,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
