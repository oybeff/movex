import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';

import '../constants/app_config.dart';
import '../constants/equipment_types.dart';
import '../services/equipment_catalog.dart';
import '../theme/app_tokens.dart';

/// Texnika turining ikonkasi.
///
/// 28 px va kattaroqda — Figma'dagi texnika fotosi (Design System →
/// «Texnika rasmlari») och-ko'k plitkada, mijoz bosh sahifasidagidek.
/// Admin (catalog.php) yuklagan rasm bo'lsa — u ustun. Kichik joylarda
/// (chip, ro'yxat tanlash) va fotosi yo'q turda — vektorli SVG: 24 px
/// fotoda mashina tanib bo'lmaydi.
class EquipmentTypeIcon extends StatelessWidget {
  const EquipmentTypeIcon(
    this.typeCode, {
    super.key,
    this.size = 24,
    this.color,
  });

  final String? typeCode;
  final double size;

  /// Faqat SVG uchun; fotoga ta'sir qilmaydi.
  final Color? color;

  static const double _photoMinSize = 28;

  /// Foto oq fonda olingan: plitka rangiga ko'paytirilganda oq «eriydi».
  static const Color _tile = AppPalette.brandSubtle;

  @override
  Widget build(BuildContext context) {
    if (size >= _photoMinSize) {
      final remote = EquipmentCatalog.iconUrl(typeCode);
      final local = EquipmentTypes.photoAsset(typeCode);
      if ((remote != null && remote.isNotEmpty) || local != null) {
        // Foto 4:3 — plitka biroz kengroq, aks holda mashina mayda chiqadi.
        final w = size * 1.3;
        Widget localPhoto() => local == null
            ? _svg()
            : Image.asset(
                local,
                fit: BoxFit.contain,
                color: _tile,
                colorBlendMode: BlendMode.multiply,
              );
        return Container(
          width: w,
          height: size,
          padding: EdgeInsets.all(size * 0.06),
          decoration: BoxDecoration(
            color: _tile,
            borderRadius: BorderRadius.circular(size * 0.22),
          ),
          child: (remote != null && remote.isNotEmpty)
              ? Image.network(
                  AppConfig.mediaUrl(remote),
                  fit: BoxFit.contain,
                  errorBuilder: (_, __, ___) => localPhoto(),
                )
              : localPhoto(),
        );
      }
      // Fotosi yo'q tur — o'sha plitka, ichida SVG: ro'yxatda hammasi bir
      // xil ko'rinadi.
      return Container(
        width: size,
        height: size,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: _tile,
          borderRadius: BorderRadius.circular(size * 0.22),
        ),
        child: _svg(size * 0.62),
      );
    }
    return _svg(size);
  }

  Widget _svg([double? side]) {
    final s = side ?? size;
    return SvgPicture.asset(
      EquipmentTypes.svgAsset(typeCode),
      width: s,
      height: s,
      fit: BoxFit.contain,
      colorFilter: color == null
          ? null
          : ColorFilter.mode(color!, BlendMode.srcIn),
    );
  }
}

/// Ikonka + tur nomi bitta qatorda. Kataloglarda va buyurtma ro'yxatlarida
/// bir xil ko'rinishi uchun alohida vidjet.
class EquipmentTypeChip extends StatelessWidget {
  const EquipmentTypeChip(
    this.typeCode, {
    super.key,
    this.iconSize = 18,
    this.textStyle,
  });

  final String? typeCode;
  final double iconSize;
  final TextStyle? textStyle;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        EquipmentTypeIcon(typeCode, size: iconSize),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            EquipmentTypes.label(typeCode),
            overflow: TextOverflow.ellipsis,
            style: textStyle,
          ),
        ),
      ],
    );
  }
}

/// Rasmi yo'q texnika uchun o'rin — yumshoq fon va KATTA ikonka.
///
/// Ilgari bu yerda kulrang (grey[200]) to'rtburchak va o'rtasida kichkina
/// belgi turardi: katta bo'sh maydon ichida 48 px ikonka "unutilgan"
/// ko'rinardi. Endi fon mashinaning rangiga ohangdosh va ikonka maydonning
/// qariyb yarmini egallaydi — kartochka to'la ko'rinadi.
class EquipmentPhotoPlaceholder extends StatelessWidget {
  const EquipmentPhotoPlaceholder(
    this.typeCode, {
    super.key,
    this.borderRadius,
  });

  final String? typeCode;
  final BorderRadius? borderRadius;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        // Ikonka maydonning kichik tomoniga qarab o'lchanadi: kartochka
        // ham, ro'yxatdagi kichik katak ham bir xil to'la ko'rinsin.
        final side = constraints.biggest.shortestSide;
        final iconSize = side.isFinite ? side * 0.7 : 64.0;
        return Container(
          decoration: BoxDecoration(
            borderRadius: borderRadius,
            // Plitka rangi bilan bir xil: ichidagi foto plitkasi chok bermaydi.
            color: EquipmentTypeIcon._tile,
          ),
          alignment: Alignment.center,
          child: EquipmentTypeIcon(typeCode, size: iconSize),
        );
      },
    );
  }
}
