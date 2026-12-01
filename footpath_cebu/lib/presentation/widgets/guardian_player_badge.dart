import 'package:flutter/material.dart';

/// An asset-free identity mark for the guardian's redacted player list.
class GuardianPlayerBadge extends StatelessWidget {
  const GuardianPlayerBadge({
    super.key,
    required this.playerId,
    required this.name,
  });

  final String playerId;
  final String name;

  static const _palette = [
    (Color(0xFF106454), Color(0xFFC4F5E6)),
    (Color(0xFF294F76), Color(0xFFDBEDFF)),
    (Color(0xFF555086), Color(0xFFEEE8FF)),
    (Color(0xFF854522), Color(0xFFFFE4CA)),
  ];

  String get _initials => name
      .trim()
      .split(RegExp(r'\s+'))
      .where((part) => part.isNotEmpty)
      .take(2)
      .map((part) => part.characters.first.toUpperCase())
      .join();

  @override
  Widget build(BuildContext context) {
    final colorIndex = playerId.codeUnits.fold(
      0,
      (index, code) => (index * 31 + code) % _palette.length,
    );
    final (background, foreground) = _palette[colorIndex];
    final initials = _initials;
    return ExcludeSemantics(
      child: AspectRatio(
        aspectRatio: 1,
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: background,
            borderRadius: BorderRadius.circular(20),
          ),
          child: Stack(
            alignment: Alignment.center,
            children: [
              FractionallySizedBox(
                widthFactor: .76,
                heightFactor: .76,
                child: FittedBox(
                  child: Icon(
                    Icons.shield_outlined,
                    color: foreground.withValues(alpha: .42),
                  ),
                ),
              ),
              Padding(
                padding: const EdgeInsets.all(26),
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: initials.isEmpty
                      ? Icon(Icons.sports_soccer, color: foreground, size: 32)
                      : Text(
                          initials,
                          style: TextStyle(
                            color: foreground,
                            fontSize: 34,
                            letterSpacing: 1,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
