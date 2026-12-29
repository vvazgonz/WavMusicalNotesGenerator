"""Comprobaciones comunes de los datos que llegan de los archivos TOML."""


def exigir(condicion, donde, que):
    if not condicion:
        raise ValueError(f"'{donde}' debe ser {que}")


def es_numero(valor, minimo, maximo):
    return type(valor) in (int, float) and minimo <= valor <= maximo


def es_lista(valor, comprobar, minimo=1):
    return isinstance(valor, list) and len(valor) >= minimo and all(map(comprobar, valor))
