"""
Анкета техники: что спросить у водителя по каждому типу.

Шерзодбек 18.12.2026: «qaysi texnikani tanlasa shunga qarab so'rovnoma
bersin… ekskavator — ishlab chiqarilgan yili, ot kuchi, zanjirli yoki
balonli, katta kichik model, JCB yoki XGMA».

Список живёт на сервере: приложение рисует форму по нему, поэтому новый
вопрос появляется без новой версии в Play Market. Год, мощность, номер и
грузоподъёмность пишутся в свои колонки equipment (`column`), остальное —
в equipment.specs (JSONB).

kind: choice (варианты), number, text. Значения вариантов — коды, названия
рядом: на экран код не попадает никогда.
"""
from typing import Any, Dict, List, Optional

from fastapi import HTTPException


def _choice(key, uz, ru, options, required=True):
    return {"key": key, "kind": "choice", "uz": uz, "ru": ru, "required": required,
            "options": [{"code": c, "uz": u, "ru": r} for c, u, r in options]}


def _num(key, uz, ru, unit_uz, unit_ru, lo, hi, required=False, column=None):
    return {"key": key, "kind": "number", "uz": uz, "ru": ru, "unit_uz": unit_uz, "unit_ru": unit_ru,
            "min": lo, "max": hi, "required": required, "column": column}


def _brand(*names):
    return _choice("brand", "Marka", "Марка",
                   [(n.lower().replace(" ", "_"), n, n) for n in names] + [("other", "Boshqa", "Другая")])


_YEAR = {"key": "year", "kind": "number", "uz": "Ishlab chiqarilgan yili", "ru": "Год выпуска",
         "unit_uz": "", "unit_ru": "", "min": 1970, "max": 2100, "required": True, "column": "year"}
_HP = _num("power_hp", "Ot kuchi", "Мощность", "o.k.", "л.с.", 5, 2000, column="power_hp")
_MODEL = {"key": "model", "kind": "text", "uz": "Model", "ru": "Модель", "required": True, "column": "model"}
_PLATE = {"key": "plate_number", "kind": "text", "uz": "Davlat raqami", "ru": "Госномер",
          "required": True, "column": "plate_number"}
# Гусеничная техника и компрессор часто без номера — не требуем
_PLATE_OPT = {**_PLATE, "required": False}

_TRACKS = _choice("undercarriage", "Yurish qismi", "Ход",
                  [("tracked", "Zanjirli", "Гусеничный"), ("wheeled", "Balonli", "Колёсный")])
_SIZE = _choice("size", "O'lchami", "Размер",
                [("mini", "Mini", "Мини"), ("medium", "O'rta", "Средний"), ("large", "Katta", "Большой")])


def _payload(required=True):
    return _num("payload_kg", "Yuk ko'tarishi", "Грузоподъёмность", "kg", "кг", 100, 120000,
                required, column="payload_kg")


SPECS: Dict[str, List[dict]] = {
    "excavator": [_brand("JCB", "XCMG", "XGMA", "CAT", "Komatsu", "Hitachi", "Hyundai", "Doosan", "Volvo"),
                  _MODEL, _TRACKS, _SIZE, _YEAR, _HP,
                  _num("bucket_m3", "Cho'mich hajmi", "Объём ковша", "m³", "м³", 0.05, 10), _PLATE_OPT],
    "backhoe_loader": [_brand("JCB", "CAT", "Case", "New Holland", "Terex", "XCMG", "MST"),
                       _MODEL, _YEAR, _HP,
                       _num("bucket_m3", "Cho'mich hajmi", "Объём ковша", "m³", "м³", 0.05, 5), _PLATE],
    "mini_excavator": [_brand("JCB", "Bobcat", "Kubota", "Yanmar", "CAT", "XCMG"),
                       _MODEL, _TRACKS, _YEAR, _HP,
                       _num("weight_t", "Og'irligi", "Вес", "t", "т", 0.5, 10), _PLATE_OPT],
    "bulldozer": [_brand("Shantui", "CAT", "Komatsu", "ChTZ", "XCMG"), _MODEL, _SIZE, _YEAR, _HP, _PLATE_OPT],
    "front_loader": [_brand("XGMA", "XCMG", "SDLG", "LiuGong", "CAT", "Komatsu", "Volvo"),
                     _MODEL, _SIZE, _YEAR, _HP,
                     _num("bucket_m3", "Cho'mich hajmi", "Объём ковша", "m³", "м³", 0.1, 15, True),
                     _payload(False), _PLATE],
    "truck_crane": [_brand("XCMG", "Zoomlion", "Sany", "Ivanovets", "Liebherr", "Kato", "Tadano"), _MODEL, _YEAR,
                    _num("lift_t", "Ko'tarish quvvati", "Грузоподъёмность крана", "t", "т", 1, 1000, True),
                    _num("boom_m", "Strela uzunligi", "Длина стрелы", "m", "м", 3, 150, True), _PLATE],
    "manipulator": [_brand("Isuzu", "Hyundai", "KamAZ", "MAN", "HOWO", "Hino"), _MODEL, _YEAR,
                    _num("lift_t", "Kran ko'tarishi", "Грузоподъёмность крана", "t", "т", 0.5, 100, True),
                    _num("boom_m", "Strela uzunligi", "Длина стрелы", "m", "м", 2, 60), _payload(), _PLATE],
    "aerial_platform": [_brand("Isuzu", "Hyundai", "GAZ", "ZIL", "KamAZ"), _MODEL, _YEAR,
                        _num("height_m", "Ko'tarilish balandligi", "Высота подъёма", "m", "м", 3, 110, True),
                        _num("basket_kg", "Savat yuk ko'tarishi", "Грузоподъёмность люльки", "kg", "кг", 50, 2000),
                        _PLATE],
    "dump_truck": [_brand("KamAZ", "HOWO", "Shacman", "MAN", "FAW", "ZIL"), _MODEL, _YEAR, _payload(),
                   _num("body_m3", "Kuzov hajmi", "Объём кузова", "m³", "м³", 1, 60, True), _HP, _PLATE],
    "concrete_mixer": [_brand("HOWO", "KamAZ", "Shacman", "MAN", "Sany", "Zoomlion"), _MODEL, _YEAR,
                       _num("drum_m3", "Baraban hajmi", "Объём барабана", "m³", "м³", 1, 20, True), _PLATE],
    "concrete_pump": [_brand("Putzmeister", "Schwing", "Sany", "Zoomlion", "XCMG"), _MODEL, _YEAR,
                      _num("boom_m", "Strela uzunligi", "Длина стрелы", "m", "м", 5, 110, True),
                      _num("output_m3h", "Unumdorligi", "Производительность", "m³/soat", "м³/ч", 5, 300), _PLATE],
    "grader": [_brand("CAT", "XCMG", "SDLG", "Komatsu", "DZ"), _MODEL, _SIZE, _YEAR, _HP,
               _num("blade_m", "Pichoq uzunligi", "Длина отвала", "m", "м", 1, 8), _PLATE],
    "roller": [_brand("Hamm", "Bomag", "XCMG", "Dynapac", "CAT", "Sakai"), _MODEL,
               _choice("drum_type", "Katok turi", "Тип катка",
                       [("smooth", "Silliq", "Гладкий"), ("pneumatic", "Balonli", "Пневмоколёсный"),
                        ("padfoot", "Kulachokli", "Кулачковый"), ("combined", "Kombinatsiyalangan", "Комбинированный")]),
               _YEAR, _num("weight_t", "Og'irligi", "Вес", "t", "т", 0.5, 40, True), _PLATE_OPT],
    "auger_drill": [_brand("Isuzu", "Hyundai", "KamAZ", "ZIL", "GAZ"), _MODEL, _YEAR,
                    _num("depth_m", "Burg'ilash chuqurligi", "Глубина бурения", "m", "м", 1, 60, True),
                    _num("diameter_mm", "Burg'i diametri", "Диаметр бура", "mm", "мм", 50, 3000, True), _PLATE],
    "tow_truck": [_brand("Isuzu", "Hyundai", "KamAZ", "MAN", "Volvo", "Shacman"), _MODEL,
                  _choice("platform", "Platforma turi", "Тип платформы",
                          [("sliding", "Suriladigan", "Сдвижная"), ("lowbed", "Past ramali tral", "Низкорамный трал"),
                           ("crane", "Manipulyatorli", "С манипулятором")]),
                  _YEAR, _payload(), _PLATE],
    "compressor": [_brand("Atlas Copco", "Airman", "Kaeser", "Remeza"), _MODEL, _YEAR,
                   _num("pressure_bar", "Bosim", "Давление", "bar", "бар", 1, 50, True),
                   _num("flow_m3min", "Unumdorligi", "Производительность", "m³/min", "м³/мин", 0.1, 60), _PLATE_OPT],
}

#: Тип, заведённый в админке, и «Boshqa texnika»
DEFAULT: List[dict] = [_MODEL, _YEAR, _HP, _payload(False), _PLATE_OPT]


def fields_for(code: Optional[str]) -> List[dict]:
    return SPECS.get(code or "", DEFAULT)


def clean(code: str, specs: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Оставить только известные ключи типа и проверить значения."""
    if not specs:
        return None
    out: Dict[str, Any] = {}
    for f in fields_for(code):
        if f.get("column") or f["key"] not in specs or specs[f["key"]] in (None, ""):
            continue
        v = specs[f["key"]]
        if f["kind"] == "choice":
            if v not in {o["code"] for o in f["options"]}:
                raise HTTPException(400, f"{f['uz']}: noto'g'ri qiymat")
        else:
            try:
                v = float(str(v).replace(",", "."))
            except ValueError:
                raise HTTPException(400, f"{f['uz']}: son kiriting")
            if not f["min"] <= v <= f["max"]:
                raise HTTPException(400, f"{f['uz']}: {f['min']} dan {f['max']} gacha bo'lishi kerak")
            v = int(v) if v == int(v) else v
        out[f["key"]] = v
    return out or None


def label_rows(code: Optional[str], specs: Optional[Dict[str, Any]], lang: str = "uz") -> List[dict]:
    """[{label, value}] для карточек: коды — словами, числа — с единицей."""
    rows = []
    for f in fields_for(code):
        if f.get("column") or not specs or f["key"] not in specs:
            continue
        v = specs[f["key"]]
        if f["kind"] == "choice":
            v = next((o[lang] for o in f["options"] if o["code"] == v), v)
        else:
            v = f"{v} {f['unit_' + lang]}".strip()
        rows.append({"label": f[lang], "value": str(v)})
    return rows
