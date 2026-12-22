# crear_admin_inicial.py exige la misma contraseña que el registro normal.
import crear_admin_inicial


def test_pide_de_nuevo_si_la_contrasena_es_vacia_debil_o_no_coincide(monkeypatch, capsys):
    respuestas = iter(["", "corta", "ClaveBuena1!", "otra", "ClaveBuena1!", "ClaveBuena1!"])
    monkeypatch.setattr(crear_admin_inicial.getpass, "getpass", lambda _texto: next(respuestas))
    assert crear_admin_inicial.pedir_contrasena() == "ClaveBuena1!"
    assert next(respuestas, None) is None
    salida = capsys.readouterr().out
    assert salida.count("No sirve") == 2 and "no coinciden" in salida
    assert "ClaveBuena1!" not in salida


def test_no_crea_admin_sin_correo(monkeypatch, capsys):
    creados = []
    monkeypatch.setattr(crear_admin_inicial.UsuariosRepositorio, "obtener_todos", lambda: [])
    monkeypatch.setattr(crear_admin_inicial.UsuariosRepositorio, "agregar", lambda **datos: creados.append(datos))
    monkeypatch.setattr("builtins.input", lambda _texto: "  ")
    crear_admin_inicial.main()
    assert creados == [] and "vacio" in capsys.readouterr().out
