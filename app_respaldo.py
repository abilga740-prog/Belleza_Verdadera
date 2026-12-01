from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
import secrets
import re
from datetime import datetime

from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

# Clave para mantener las sesiones durante los reinicios
app.secret_key = "belleza_verdadera_clave_local_2026"


# ==========================================
# CONEXIÓN CON LA BASE DE DATOS
# ==========================================

def conectar():
    conexion = sqlite3.connect("database.db")
    conexion.row_factory = sqlite3.Row
    return conexion


# ==========================================
# CREAR TABLAS
# ==========================================

def crear_base_datos():

    conexion = conectar()

    # Tabla de usuarios
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            usuario TEXT UNIQUE NOT NULL,
            contrasena TEXT NOT NULL,
            rol TEXT NOT NULL
        )
    """)

    # Tabla de productos
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            descripcion TEXT,
            precio REAL NOT NULL,
            categoria TEXT NOT NULL,
            imagen TEXT,
            stock INTEGER DEFAULT 0
        )
    """)

    # Tabla de categorías
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS categorias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL
        )
    """)

    # Categorías iniciales
    categorias_iniciales = [
        ("Maquillaje",),
        ("Cuidado facial",),
        ("Uñas",),
        ("Accesorios",)
    ]

    conexion.executemany("""
        INSERT OR IGNORE INTO categorias (nombre)
        VALUES (?)
    """, categorias_iniciales)

    # Tabla de ventas
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS ventas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            total REAL NOT NULL,
            fecha TEXT NOT NULL,
            estado TEXT DEFAULT 'Pendiente',
            FOREIGN KEY (cliente_id) REFERENCES usuarios(id)
        )
    """)

    # Detalle de ventas
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS detalle_venta (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            venta_id INTEGER NOT NULL,
            producto_id INTEGER NOT NULL,
            cantidad INTEGER NOT NULL,
            precio REAL NOT NULL,
            FOREIGN KEY (venta_id) REFERENCES ventas(id),
            FOREIGN KEY (producto_id) REFERENCES productos(id)
        )
    """)

    # Crear administradora si no existe
    admin = conexion.execute(
        "SELECT id FROM usuarios WHERE usuario = ?",
        ("admin_belleza",)
    ).fetchone()

    if admin is None:

        contrasena_admin = "BellezaAdmin#2026"

        conexion.execute("""
            INSERT INTO usuarios
            (nombre, usuario, contrasena, rol)
            VALUES (?, ?, ?, ?)
        """, (
            "Administradora",
            "admin_belleza",
            generate_password_hash(contrasena_admin),
            "administradora"
        ))

        print("CUENTA DE ADMINISTRADORA CREADA")
        print("Usuario: admin_belleza")
        print("Contraseña: BellezaAdmin#2026")

    conexion.commit()
    conexion.close()


# ==========================================
# INICIO DE SESIÓN
# ==========================================

@app.route("/", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        usuario = request.form.get("usuario", "").strip()
        contrasena = request.form.get("contrasena", "")

        conexion = conectar()

        cuenta = conexion.execute(
            "SELECT * FROM usuarios WHERE usuario = ?",
            (usuario,)
        ).fetchone()

        conexion.close()

        if cuenta and check_password_hash(cuenta["contrasena"], contrasena):

            session["usuario"] = cuenta["usuario"]
            session["rol"] = cuenta["rol"]
            session["nombre"] = cuenta["nombre"]

            return redirect(url_for("tienda"))

        flash("Usuario o contraseña incorrectos.")

    return render_template("login.html")


# ==========================================
# REGISTRO DE CLIENTES
# ==========================================

@app.route("/registro", methods=["GET", "POST"])
def registro():

    if request.method == "POST":

        nombre = request.form.get("nombre", "").strip()

        if not nombre:
            flash("Escribe tu nombre.")
            return redirect(url_for("registro"))

        base = re.sub(r"[^a-z0-9]", "", nombre.lower())

        if not base:
            flash("Escribe un nombre válido.")
            return redirect(url_for("registro"))

        conexion = conectar()

        while True:

            usuario = base[:12] + str(secrets.randbelow(9000) + 1000)

            existe = conexion.execute(
                "SELECT id FROM usuarios WHERE usuario = ?",
                (usuario,)
            ).fetchone()

            if existe is None:
                break

        contrasena = secrets.token_urlsafe(9)

        conexion.execute("""
            INSERT INTO usuarios
            (nombre, usuario, contrasena, rol)
            VALUES (?, ?, ?, ?)
        """, (
            nombre,
            usuario,
            generate_password_hash(contrasena),
            "cliente"
        ))

        conexion.commit()
        conexion.close()

        flash(
            f"¡Cuenta creada! Usuario: {usuario} | "
            f"Contraseña: {contrasena}. Guarda estos datos."
        )

        return redirect(url_for("login"))

    return render_template("registro.html")

# ==========================================
# AGREGAR PRODUCTOS AL CARRITO
# ==========================================

@app.route("/agregar-carrito/<int:id>", methods=["POST"])
def agregar_carrito(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    conexion = conectar()

    producto = conexion.execute(
        "SELECT id, nombre, precio, stock FROM productos WHERE id = ?",
        (id,)
    ).fetchone()

    conexion.close()

    if producto is None:
        flash("El producto no existe.")
        return redirect(url_for("tienda"))

    carrito = session.get("carrito", {})
    cantidad_actual = carrito.get(str(id), 0)

    if cantidad_actual >= producto["stock"]:
        flash("No hay más unidades disponibles de este producto.")
        return redirect(url_for("tienda"))

    carrito[str(id)] = cantidad_actual + 1

    session["carrito"] = carrito

    flash("¡Producto agregado al carrito!")

    return redirect(url_for("tienda"))
# ==========================================
# MIS COMPRAS DEL CLIENTE
# ==========================================

@app.route("/mis-compras")
def mis_compras():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    conexion = conectar()

    cliente = conexion.execute(
        "SELECT id FROM usuarios WHERE usuario = ?",
        (session["usuario"],)
    ).fetchone()

    ventas = conexion.execute("""
        SELECT id, total, fecha, estado
        FROM ventas
        WHERE cliente_id = ?
        ORDER BY id DESC
    """, (cliente["id"],)).fetchall()

    conexion.close()

    return render_template("mis_compras.html", ventas=ventas)

# ==========================================
# CANCELAR PEDIDO DEL CLIENTE
# ==========================================

@app.route("/cancelar-pedido/<int:id>", methods=["POST"])
def cancelar_pedido(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    conexion = conectar()

    try:
        conexion.execute("BEGIN")

        cliente = conexion.execute(
            "SELECT id FROM usuarios WHERE usuario = ?",
            (session["usuario"],)
        ).fetchone()

        venta = conexion.execute("""
            SELECT id, estado
            FROM ventas
            WHERE id = ? AND cliente_id = ?
        """, (id, cliente["id"])).fetchone()

        if venta is None:
            raise ValueError("No se encontró este pedido.")

        if venta["estado"] != "Pendiente":
            raise ValueError("Este pedido ya no se puede cancelar.")

        detalles = conexion.execute("""
            SELECT producto_id, cantidad
            FROM detalle_venta
            WHERE venta_id = ?
        """, (id,)).fetchall()

        for detalle in detalles:
            conexion.execute("""
                UPDATE productos
                SET stock = stock + ?
                WHERE id = ?
            """, (detalle["cantidad"], detalle["producto_id"]))

        conexion.execute("""
            UPDATE ventas
            SET estado = 'Cancelada'
            WHERE id = ?
        """, (id,))

        conexion.commit()

        flash("¡Tu pedido fue cancelado correctamente!")

    except (ValueError, sqlite3.Error) as error:
        conexion.rollback()
        flash(str(error))

    finally:
        conexion.close()

    return redirect(url_for("mis_compras"))

# ==========================================
# VISUALIZAR CARRITO DE COMPRAS
# ==========================================

@app.route("/carrito")
def ver_carrito():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    conexion = conectar()

    carrito = session.get("carrito", {})
    productos_carrito = []
    total = 0

    for id_producto, cantidad in carrito.items():

        producto = conexion.execute(
            "SELECT * FROM productos WHERE id = ?",
            (id_producto,)
        ).fetchone()

        if producto:

            subtotal = producto["precio"] * cantidad

            productos_carrito.append({
                "producto": producto,
                "cantidad": cantidad,
                "subtotal": subtotal
            })

            total += subtotal

    conexion.close()

    return render_template(
        "carrito.html",
        productos=productos_carrito,
        total=total
    )

# ==========================================
# FINALIZAR COMPRA
# ==========================================

@app.route("/finalizar-compra", methods=["POST"])
def finalizar_compra():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    carrito = session.get("carrito", {})

    if not carrito:
        flash("Tu carrito está vacío.")
        return redirect(url_for("ver_carrito"))

    conexion = conectar()

    try:
        conexion.execute("BEGIN")

        cliente = conexion.execute(
            "SELECT id FROM usuarios WHERE usuario = ?",
            (session["usuario"],)
        ).fetchone()

        if cliente is None:
            raise ValueError("No se encontró el cliente.")

        total = 0
        detalles = []

        for id_producto, cantidad in carrito.items():

            producto = conexion.execute(
                "SELECT * FROM productos WHERE id = ?",
                (id_producto,)
            ).fetchone()

            if producto is None or cantidad <= 0:
                raise ValueError("Un producto ya no está disponible.")

            if producto["stock"] < cantidad:
                raise ValueError(
                    f"No hay existencias suficientes de {producto['nombre']}."
                )

            subtotal = producto["precio"] * cantidad
            total += subtotal

            detalles.append((
                producto["id"],
                cantidad,
                producto["precio"]
            ))

        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cursor = conexion.execute("""
            INSERT INTO ventas (cliente_id, total, fecha, estado)
            VALUES (?, ?, ?, ?)
        """, (
            cliente["id"],
            total,
            fecha,
            "Pendiente"
        ))

        venta_id = cursor.lastrowid

        for producto_id, cantidad, precio in detalles:

            conexion.execute("""
                INSERT INTO detalle_venta
                (venta_id, producto_id, cantidad, precio)
                VALUES (?, ?, ?, ?)
            """, (
                venta_id,
                producto_id,
                cantidad,
                precio
            ))

            conexion.execute("""
                UPDATE productos
                SET stock = stock - ?
                WHERE id = ?
            """, (
                cantidad,
                producto_id
            ))

        conexion.commit()

        session.pop("carrito", None)

        flash("¡Compra registrada correctamente!")

        return redirect(url_for("tienda"))

    except (ValueError, sqlite3.Error) as error:

        conexion.rollback()
        flash(str(error))

        return redirect(url_for("ver_carrito"))

    finally:
        conexion.close()


# ==========================================
# TIENDA DEL CLIENTE
# ==========================================

@app.route("/tienda")
def tienda():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] == "administradora":
        return redirect(url_for("administracion"))

    conexion = conectar()

    productos = conexion.execute(
        "SELECT * FROM productos ORDER BY id DESC"
    ).fetchall()

    conexion.close()

    return render_template(
        "tienda.html",
        nombre=session["nombre"],
        rol=session["rol"],
        productos=productos
    )


# ==========================================
# PANEL DE ADMINISTRACIÓN
# ==========================================

@app.route("/administracion")
def administracion():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    return render_template(
        "administracion.html",
        nombre=session["nombre"]
    )


# ==========================================
# ADMINISTRAR CATEGORÍAS
# ==========================================

@app.route("/categorias-admin", methods=["GET", "POST"])
def categorias_admin():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    if request.method == "POST":

        nombre = request.form.get("nombre", "").strip()

        if nombre:

            try:
                conexion.execute(
                    "INSERT INTO categorias (nombre) VALUES (?)",
                    (nombre,)
                )

                conexion.commit()
                flash("¡Categoría agregada correctamente!")

            except sqlite3.IntegrityError:
                flash("Esa categoría ya existe.")

        else:
            flash("Escribe el nombre de la categoría.")

        conexion.close()

        return redirect(url_for("categorias_admin"))

    categorias = conexion.execute(
        "SELECT * FROM categorias ORDER BY nombre"
    ).fetchall()

    conexion.close()

    return render_template(
        "categorias.html",
        categorias=categorias
    )


# ==========================================
# ELIMINAR CATEGORÍAS
# ==========================================

@app.route("/eliminar-categoria/<int:id>", methods=["POST"])
def eliminar_categoria(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para realizar esta acción.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    categoria = conexion.execute(
        "SELECT nombre FROM categorias WHERE id = ?",
        (id,)
    ).fetchone()

    if categoria:

        productos = conexion.execute(
            "SELECT id FROM productos WHERE categoria = ?",
            (categoria["nombre"],)
        ).fetchone()

        if productos:

            flash("No puedes eliminar una categoría que tiene productos.")

        else:

            conexion.execute(
                "DELETE FROM categorias WHERE id = ?",
                (id,)
            )

            conexion.commit()
            flash("Categoría eliminada correctamente.")

    else:
        flash("La categoría no existe.")

    conexion.close()

    return redirect(url_for("categorias_admin"))


# ==========================================
# ADMINISTRAR PRODUCTOS
# ==========================================

@app.route("/productos-admin", methods=["GET", "POST"])
def productos_admin():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    if request.method == "POST":

        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        categoria = request.form.get("categoria", "").strip()

        try:

            precio = float(request.form.get("precio", 0))
            stock = int(request.form.get("stock", 0))

            if not nombre or not categoria or precio <= 0 or stock < 0:
                raise ValueError

            conexion.execute("""
                INSERT INTO productos
                (nombre, descripcion, precio, categoria, stock)
                VALUES (?, ?, ?, ?, ?)
            """, (
                nombre,
                descripcion,
                precio,
                categoria,
                stock
            ))

            conexion.commit()
            flash("¡Producto agregado correctamente!")

        except ValueError:
            flash("Revisa los datos y escribe un precio y stock válidos.")

        conexion.close()

        return redirect(url_for("productos_admin"))

    productos = conexion.execute(
        "SELECT * FROM productos ORDER BY id DESC"
    ).fetchall()

    conexion.close()

    return render_template(
        "productos.html",
        productos=productos
    )


# ==========================================
# EDITAR PRODUCTOS
# ==========================================

@app.route("/editar-producto/<int:id>", methods=["GET", "POST"])
def editar_producto(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para realizar esta acción.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    producto = conexion.execute(
        "SELECT * FROM productos WHERE id = ?",
        (id,)
    ).fetchone()

    if producto is None:

        conexion.close()
        flash("El producto no existe.")

        return redirect(url_for("productos_admin"))

    if request.method == "POST":

        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        categoria = request.form.get("categoria", "").strip()

        try:

            precio = float(request.form.get("precio", 0))
            stock = int(request.form.get("stock", 0))

            if not nombre or not categoria or precio <= 0 or stock < 0:
                raise ValueError

            conexion.execute("""
                UPDATE productos
                SET nombre = ?, descripcion = ?, precio = ?,
                    categoria = ?, stock = ?
                WHERE id = ?
            """, (
                nombre,
                descripcion,
                precio,
                categoria,
                stock,
                id
            ))

            conexion.commit()
            conexion.close()

            flash("¡Producto actualizado correctamente!")

            return redirect(url_for("productos_admin"))

        except ValueError:
            flash("Revisa los datos del producto.")

    conexion.close()

    return render_template(
        "editar_producto.html",
        producto=producto
    )


# ==========================================
# ELIMINAR PRODUCTOS
# ==========================================

@app.route("/eliminar-producto/<int:id>", methods=["POST"])
def eliminar_producto(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para realizar esta acción.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    conexion.execute(
        "DELETE FROM productos WHERE id = ?",
        (id,)
    )

    conexion.commit()
    conexion.close()

    flash("Producto eliminado correctamente.")

    return redirect(url_for("productos_admin"))

# ==========================================
# CONSULTAR CLIENTES
# ==========================================

@app.route("/clientes-admin")
def clientes_admin():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    clientes = conexion.execute("""
        SELECT id, nombre, usuario, rol
        FROM usuarios
        WHERE rol = 'cliente'
        ORDER BY nombre
    """).fetchall()

    conexion.close()

    return render_template(
        "clientes.html",
        clientes=clientes
    )
# ==========================================
# CONSULTAR VENTAS
# ==========================================

@app.route("/ventas-admin")
def ventas_admin():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    ventas = conexion.execute("""
        SELECT ventas.id, usuarios.nombre AS cliente,
               ventas.total, ventas.fecha, ventas.estado
        FROM ventas
        INNER JOIN usuarios
        ON ventas.cliente_id = usuarios.id
        ORDER BY ventas.id DESC
    """).fetchall()

    conexion.close()

    return render_template(
        "ventas.html",
        ventas=ventas
    )
# ==========================================
# CANCELAR VENTA DESDE ADMINISTRACIÓN
# ==========================================

@app.route("/cancelar-venta/<int:id>", methods=["POST"])
def cancelar_venta(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para realizar esta acción.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    try:
        conexion.execute("BEGIN")

        venta = conexion.execute(
            "SELECT id, estado FROM ventas WHERE id = ?",
            (id,)
        ).fetchone()

        if venta is None:
            raise ValueError("La venta no existe.")

        if venta["estado"] != "Pendiente":
            raise ValueError("Esta venta ya no se puede cancelar.")

        detalles = conexion.execute("""
            SELECT producto_id, cantidad
            FROM detalle_venta
            WHERE venta_id = ?
        """, (id,)).fetchall()

        for detalle in detalles:
            conexion.execute("""
                UPDATE productos
                SET stock = stock + ?
                WHERE id = ?
            """, (detalle["cantidad"], detalle["producto_id"]))

        conexion.execute("""
            UPDATE ventas
            SET estado = 'Cancelada'
            WHERE id = ?
        """, (id,))

        conexion.commit()

        flash("¡Venta cancelada correctamente!")

    except (ValueError, sqlite3.Error) as error:
        conexion.rollback()
        flash(str(error))

    finally:
        conexion.close()

    return redirect(url_for("ventas_admin"))
# ==========================================
# CERRAR SESIÓN
# ==========================================

@app.route("/cerrar-sesion")
def cerrar_sesion():

    session.clear()

    return redirect(url_for("login"))


# ==========================================
# EJECUTAR APLICACIÓN
# ==========================================

if __name__ == "__main__":

    crear_base_datos()

    app.run(debug=True)