import 'package:flutter/material.dart';

import 'guardian_player_badge.dart';

class GuardianPlayerTile extends StatelessWidget {
  const GuardianPlayerTile({
    super.key,
    required this.playerId,
    required this.name,
    required this.onPressed,
  });

  final String playerId;
  final String name;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final label = name.trim().isEmpty ? 'Player' : name;
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(24),
    );

    return Semantics(
      label: 'Open ${label} profile',
      button: true,
      onTap: onPressed,
      excludeSemantics: true,
      child: Material(
        color: Colors.transparent,
        shape: shape,
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onPressed,
          customBorder: shape,
          focusColor: colors.primary.withValues(alpha: .24),
          hoverColor: colors.primary.withValues(alpha: .12),
          child: Padding(
            padding: const EdgeInsets.all(8),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                GuardianPlayerBadge(playerId: playerId, name: name),
                const SizedBox(height: 12),
                Text(
                  label,
                  textAlign: TextAlign.center,
                  style: theme.textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
