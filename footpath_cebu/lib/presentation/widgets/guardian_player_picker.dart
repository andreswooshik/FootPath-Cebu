import 'package:flutter/material.dart';

import 'package:footpath_cebu/domain/entities/player.dart';

import 'guardian_player_tile.dart';

class GuardianPlayerPicker extends StatelessWidget {
  const GuardianPlayerPicker({
    super.key,
    required this.players,
    required this.onSelected,
  });

  final List<Player> players;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return LayoutBuilder(
      builder: (context, constraints) {
        const spacing = 12.0;
        final horizontalPadding = constraints.maxWidth < 400 ? 16.0 : 24.0;
        final available = constraints.maxWidth - horizontalPadding * 2;
        final tileWidth = ((available - spacing) / 2).clamp(0.0, 144.0);
        return ListView(
          padding: EdgeInsets.fromLTRB(
            horizontalPadding,
            48,
            horizontalPadding,
            32,
          ),
          children: [
            Semantics(
              header: true,
              child: Text(
                'Choose a player',
                textAlign: TextAlign.center,
                style: theme.textTheme.headlineMedium?.copyWith(
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
            const SizedBox(height: 24),
            Wrap(
              alignment: WrapAlignment.center,
              spacing: spacing,
              runSpacing: 16,
              children: [
                for (final player in players)
                  SizedBox(
                    width: tileWidth,
                    child: GuardianPlayerTile(
                      key: ValueKey(player.id),
                      playerId: player.id,
                      name: player.name,
                      onPressed: () => onSelected(player.id),
                    ),
                  ),
              ],
            ),
          ],
        );
      },
    );
  }
}
