import 'package:flutter/material.dart';

import 'package:footpath_cebu/presentation/widgets/role_navigation.dart';

const _coachDestinations = [
  (Icons.groups_outlined, 'Squad'),
  (Icons.fitness_center_outlined, 'Training'),
  (Icons.trending_up_outlined, 'Progress'),
  (Icons.person_outline, 'Profile'),
];

class CoachBottomNav extends RoleBar {
  const CoachBottomNav({
    super.key,
    required super.selectedIndex,
    required super.onDestinationSelected,
  }) : super(destinations: _coachDestinations);
}

class CoachNavigationRail extends RoleRail {
  const CoachNavigationRail({
    super.key,
    required super.selectedIndex,
    required super.onDestinationSelected,
    super.extended,
  }) : super(destinations: _coachDestinations);
}
