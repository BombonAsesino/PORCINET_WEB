# tests/test_auth_flask.py
import pytest
from werkzeug.security import generate_password_hash, check_password_hash

from app import app        # tu app Flask real
from extensions import db  # tu instancia de SQLAlchemy
from models import Usuario, Rol


# ---------- FIXTURES ----------

@pytest.fixture
def app_context():
    """Crea un contexto de app para las pruebas."""
    app.config["TESTING"] = True
    with app.app_context():
        yield


@pytest.fixture
def client(app_context):
    """Cliente de pruebas de Flask (para llamar a /login)."""
    return app.test_client()


@pytest.fixture
def test_user(app_context):
    """
    Crea (o reutiliza) un usuario real en la BD para probar el login.
    """
    correo = "test.login@porcinet.com"
    password_plano = "Test1234"

    # Aseguramos que exista el rol Productor
    rol_prod = Rol.query.filter_by(nombre="Productor").first()
    if not rol_prod:
        rol_prod = Rol(nombre="Productor", descripcion="Operación diaria")
        db.session.add(rol_prod)
        db.session.commit()

    usuario = Usuario.query.filter_by(correo=correo).first()
    if not usuario:
        usuario = Usuario(
            nombre="Usuario Prueba",
            correo=correo,
            contrasena=generate_password_hash(password_plano),
            rol_id=rol_prod.id,
        )
        db.session.add(usuario)
        db.session.commit()

    return correo, password_plano


# ---------- TESTS (CAJA BLANCA) ----------

def test_check_password_hash_true_false():
    """
    Ejecutar verify_password (hash, password) y comprobar TRUE/FALSE.
    Corresponde al primer paso del Test Case P12.
    """
    password = "MiContraSegura!"
    hash_guardado = generate_password_hash(password)

    assert check_password_hash(hash_guardado, password) is True
    assert check_password_hash(hash_guardado, "otra_clave") is False


def test_login_ok_redirige_dashboard(client, test_user):
    """
    Validar ruta POST /login con credenciales correctas.
    Debe redirigir al dashboard (admin o productor).
    """
    correo, password_plano = test_user

    response = client.post(
        "/login",
        data={"correo": correo, "contrasena": password_plano},
        follow_redirects=False,
    )

    # Debe responder con redirección
    assert response.status_code == 302
    location = response.headers.get("Location", "")
    # Puede ir a /admin o /producer, según el rol
    assert "/admin" in location or "/producer" in location


def test_login_bloquea_contrasena_incorrecta(client, test_user):
    """
    Forzar error enviando contraseña incorrecta.
    Debe permanecer en login y mostrar 'Credenciales incorrectas'.
    """
    correo, _ = test_user

    response = client.post(
        "/login",
        data={"correo": correo, "contrasena": "ClaveIncorrecta"},
        follow_redirects=True,  # seguimos la redirección para ver el mensaje
    )

    assert response.status_code == 200
    # Buscamos el flash que tú mismo usas en app.py
    assert b"Credenciales incorrectas" in response.data
