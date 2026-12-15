/// Binary megabytes, matching the Django per-file limit.
abstract final class UploadLimits {
  static const megabytes = 50;
  static const bytes = megabytes * 1024 * 1024;
  static const label = '$megabytes MB';
  static const tooLarge = 'File must not exceed $label.';
  static const photoHint = 'JPG, PNG or WebP, max $label.';
  static const documentHint = 'PDF, JPG or PNG, max $label.';
}
