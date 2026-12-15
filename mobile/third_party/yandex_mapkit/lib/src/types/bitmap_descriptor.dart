part of yandex_mapkit;

/// Defines a bitmap image.
/// Used to provide Bitmap objects from different input sources.
class BitmapDescriptor extends Equatable {
  /// Serialized information about this bitmap image
  final Map<String, dynamic> _json;

  const BitmapDescriptor._(this._json);

  /// Creates a [BitmapDescriptor] from an asset image.
  factory BitmapDescriptor.fromAssetImage(String assetName) {
    return BitmapDescriptor._({
      'type': 'fromAssetImage',
      'assetName': assetName
    });
  }

  /// Creates a [BitmapDescriptor] using an array of bytes that must be encoded as PNG.
  factory BitmapDescriptor.fromBytes(Uint8List byteData) {
    return BitmapDescriptor._({
      'type': 'fromBytes',
      'rawImageData': byteData
    });
  }

  Map<String, dynamic> toJson() => _json;

  // MoveX (15.12.2026): PNG сравниваем по ССЫЛКЕ, а не побайтно. Карта
  // сравнивает и хеширует метки на каждой перерисовке, и с движущимися
  // машинами (10 кадров/с) побайтное сравнение десятков КБ на метку
  // тормозило весь UI. Иконки в приложении кэшируются, тот же Uint8List
  // = та же картинка.
  @override
  List<Object> get props => <Object>[
    _json['type'] as Object,
    _json['type'] == 'fromBytes' ? _SameBytes(_json['rawImageData'] as Uint8List) : (_json['assetName'] ?? '') as Object
  ];

  @override
  bool get stringify => true;
}

class _SameBytes {
  const _SameBytes(this.bytes);

  final Uint8List bytes;

  @override
  bool operator ==(Object other) => other is _SameBytes && identical(other.bytes, bytes);

  @override
  int get hashCode => identityHashCode(bytes);
}
