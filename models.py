# models.py
from extensions import db
from datetime import datetime  # <-- necesitado para datetime.utcnow

class Rol(db.Model):
    __tablename__ = 'roles'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), nullable=False)
    descripcion = db.Column(db.String(255))

class Usuario(db.Model):
    __tablename__ = 'usuarios'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    correo = db.Column(db.String(100), unique=True, nullable=False)
    contrasena = db.Column(db.String(255), nullable=False)
    rol_id = db.Column(db.Integer, db.ForeignKey('roles.id'), nullable=False)

# models.py (añadir debajo de Usuario)
class Animal(db.Model):
    __tablename__ = "animales"
    id = db.Column(db.Integer, primary_key=True)
    codigo_animal = db.Column(db.String(20), nullable=False, unique=True)
    nombre = db.Column(db.String(100))
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)

class RegistroSalud(db.Model):
    __tablename__ = "registros_salud"
    id = db.Column(db.Integer, primary_key=True)
    animal_id = db.Column(db.Integer, db.ForeignKey("animales.id"), nullable=False)
    fecha = db.Column(db.Date, nullable=False)
    descripcion = db.Column(db.String(255))
    tratamiento = db.Column(db.String(255), nullable=False)
    costo = db.Column(db.Numeric(10, 2), default=0)  # opcional

# models.py (añadir debajo de RegistroSalud)
class Alimentacion(db.Model):
    __tablename__ = "alimentacion"
    id = db.Column(db.Integer, primary_key=True)
    animal_id = db.Column(db.Integer, db.ForeignKey("animales.id"), nullable=False)
    fecha = db.Column(db.Date, nullable=False)
    categoria = db.Column(db.String(100), nullable=False)   # concentrado, maíz, suero, etc.
    cantidad = db.Column(db.Numeric(10, 2))                  # opcional
    costo = db.Column(db.Numeric(10, 2), nullable=False)     # validado > 0
    descripcion = db.Column(db.String(255))

class Alerta(db.Model):
    __tablename__ = "alertas"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    titulo = db.Column(db.String(120), nullable=False)
    descripcion = db.Column(db.String(255))
    cuando = db.Column(db.DateTime, nullable=False)   # fecha + hora obligatoria
    estado = db.Column(db.String(20), default="pendiente")  # pendiente | hecho

class Inventario(db.Model):
    __tablename__ = "inventario"
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    nombre_insumo = db.Column(db.String(100), nullable=False)
    categoria = db.Column(db.String(30))                  # enum en MySQL; aquí String para compatibilidad
    cantidad = db.Column(db.Numeric(10, 2), nullable=False)
    unidad = db.Column(db.String(20))                     # ej: kg, lt, unid
    costo_unitario = db.Column(db.Numeric(10, 2), default=0)