# Errores de reglas de negocio (datos que no tienen sentido para el negocio,
# como un pago mayor al saldo de la factura). app.py los convierte en una
# respuesta 400 con el mensaje, en vez del 500 generico, para que el usuario
# sepa que corregir. Hereda de ValueError para que la importacion desde Excel
# (routers/importacion.py) los siga reportando por fila como hasta ahora.


class ErrorDeNegocio(ValueError):
    pass
