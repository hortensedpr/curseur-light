"""Mise en forme des nombres à la française, pour tous les messages affichés.

Les séparateurs sont des espaces fines insécables (U+202F), comme le veut
la typographie française : « 1 234,50 € », « 20 % ».
"""

FINE = " "


def euros(valeur: float) -> str:
    """Montant en euros.

    >>> euros(1234.5) == "1" + FINE + "234,50 €"
    True
    """
    return f"{valeur:,.2f}".replace(",", FINE).replace(".", ",") + " €"


def pct(ratio: float, signe: bool = False) -> str:
    """Ratio en pourcentage arrondi (0,2 → « 20 % »).

    >>> pct(-0.2, signe=True) == "-20" + FINE + "%"
    True
    """
    return f"{ratio * 100:{'+' if signe else ''}.0f}" + FINE + "%"


def nombre(valeur: float, decimales: int = 1) -> str:
    """Nombre décimal avec une virgule.

    >>> nombre(1.8)
    '1,8'
    """
    return f"{valeur:.{decimales}f}".replace(".", ",")
