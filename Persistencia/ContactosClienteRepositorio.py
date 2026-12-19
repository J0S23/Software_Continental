from base_de_datos import SessionLocal
from errores import ErrorDeNegocio
from Modulos.Clientes import Clientes
from Modulos.ContactosCliente import TIPOS_CONTACTO, ContactoCliente


class ContactosClienteRepositorio:
    """CRUD de contactos de cliente. Reglas:
    - el cliente debe existir;
    - el tipo de contacto debe ser uno de TIPOS_CONTACTO;
    - el correo, si viene, debe parecer un correo;
    - solo UN contacto principal por cliente: al marcar uno como principal,
      los demas de ese cliente dejan de serlo (en la misma transaccion)."""

    @staticmethod
    def _validar(db, cliente_id, tipo_contacto, correo):
        if cliente_id is not None and not db.get(Clientes, int(cliente_id)):
            raise ErrorDeNegocio(f"El cliente {int(cliente_id)} no existe.")
        if tipo_contacto and tipo_contacto not in TIPOS_CONTACTO:
            raise ErrorDeNegocio(
                f"Tipo de contacto '{tipo_contacto}' no valido. Usa: {', '.join(TIPOS_CONTACTO)}."
            )
        if correo and ("@" not in correo or "." not in correo.split("@")[-1]):
            raise ErrorDeNegocio(f"El correo '{correo}' no es valido.")

    @staticmethod
    def _quitar_otros_principales(db, cliente_id, excepto_id=None):
        query = db.query(ContactoCliente).filter(
            ContactoCliente.cliente_id == cliente_id, ContactoCliente.contacto_principal.is_(True)
        )
        if excepto_id is not None:
            query = query.filter(ContactoCliente.id != excepto_id)
        for otro in query.all():
            otro.contacto_principal = False

    @staticmethod
    def agregar(cliente_id, nombre, cargo=None, area=None, telefono=None, celular=None,
                correo=None, tipo_contacto=None, contacto_principal=False, observaciones=None,
                sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            ContactosClienteRepositorio._validar(db, cliente_id, tipo_contacto, correo)
            cliente_id = int(cliente_id)
            if contacto_principal:
                ContactosClienteRepositorio._quitar_otros_principales(db, cliente_id)
            contacto = ContactoCliente(
                cliente_id=cliente_id, nombre=nombre, cargo=cargo, area=area, telefono=telefono,
                celular=celular, correo=correo, tipo_contacto=tipo_contacto,
                contacto_principal=bool(contacto_principal), observaciones=observaciones,
            )
            db.add(contacto)
            if sesion is None:
                db.commit()
                db.refresh(contacto)
            else:
                db.flush()
            return contacto
        except Exception:
            if sesion is None:
                db.rollback()
            raise
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def obtener_todos():
        db = SessionLocal()
        try:
            return db.query(ContactoCliente).order_by(ContactoCliente.id).all()
        finally:
            db.close()

    @staticmethod
    def obtener_por_id(contacto_id):
        db = SessionLocal()
        try:
            return db.get(ContactoCliente, contacto_id)
        finally:
            db.close()

    @staticmethod
    def obtener_por_cliente(cliente_id):
        """Contactos del cliente, el principal primero."""
        db = SessionLocal()
        try:
            return (
                db.query(ContactoCliente)
                .filter(ContactoCliente.cliente_id == cliente_id)
                .order_by(ContactoCliente.contacto_principal.desc(), ContactoCliente.id)
                .all()
            )
        finally:
            db.close()

    @staticmethod
    def actualizar(contacto_id, sesion=None, **campos):
        db = sesion if sesion is not None else SessionLocal()
        try:
            contacto = db.get(ContactoCliente, contacto_id)
            if not contacto:
                return None
            cliente_id = campos.get("cliente_id", contacto.cliente_id)
            ContactosClienteRepositorio._validar(
                db, cliente_id, campos.get("tipo_contacto"), campos.get("correo")
            )
            if "cliente_id" in campos:
                campos["cliente_id"] = int(campos["cliente_id"])
            for nombre_campo, valor in campos.items():
                setattr(contacto, nombre_campo, valor)
            if contacto.contacto_principal:
                ContactosClienteRepositorio._quitar_otros_principales(
                    db, contacto.cliente_id, excepto_id=contacto.id
                )
            if sesion is None:
                db.commit()
                db.refresh(contacto)
            else:
                db.flush()
            return contacto
        except Exception:
            if sesion is None:
                db.rollback()
            raise
        finally:
            if sesion is None:
                db.close()

    @staticmethod
    def eliminar(contacto_id, sesion=None):
        db = sesion if sesion is not None else SessionLocal()
        try:
            contacto = db.get(ContactoCliente, contacto_id)
            if not contacto:
                return False
            db.delete(contacto)
            if sesion is None:
                db.commit()
            else:
                db.flush()
            return True
        finally:
            if sesion is None:
                db.close()
