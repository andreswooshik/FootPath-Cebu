import 'package:flutter/material.dart';

class DirectorySearch extends StatelessWidget {
  const DirectorySearch({
    super.key,
    required this.hint,
    required this.onChanged,
    required this.controller,
  });
  final String hint;
  final TextEditingController controller;

  final ValueChanged<String> onChanged;

  /// Clearing the field also resets the active list filter.
  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: controller,
      textInputAction: TextInputAction.search,
      onChanged: onChanged,
      decoration: InputDecoration(
        hintText: hint,
        prefixIcon: const Icon(Icons.search),
        suffixIcon: ValueListenableBuilder<TextEditingValue>(
          valueListenable: controller,
          builder: (_, value, _) => value.text.isEmpty
              ? const SizedBox.shrink()
              : IconButton(
                  tooltip: 'Clear search',
                  icon: const Icon(Icons.close),
                  onPressed: () {
                    controller.clear();
                    onChanged('');
                  },
                ),
        ),
      ),
    );
  }
}
