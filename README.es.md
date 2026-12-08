# REBBECA

Candidato de desarrollo portátil de la plataforma de ingeniería autohospedada. Este árbol valida el núcleo cognitivo SQLite existente y una comprobación local acotada. [English](README.md).

## Ejecutar la primera comprobación

Usa Linux con Python 3.11 o posterior y SQLite con FTS5. Puedes copiar el código a una instalación nueva con `python3 install.py /ruta/nueva/rebbeca` y cambiar a ese directorio. Ejecuta las órdenes desde la instalación o desde este árbol y usa un directorio de datos externo con permisos 0700.

```sh
DATA="$(mktemp -d)"
python3 -m rebbeca --data-dir "$DATA" health
python3 -m rebbeca --data-dir "$DATA" register example
printf '{"enabled":true}\n' > "$DATA/projects/example/settings.json"
python3 -m rebbeca --data-dir "$DATA" verify-json example settings.json enabled
```

La comprobación guarda evidencia en la base de datos local. Funciona sin proveedor, red ni cuenta externa. La revisión de procedencia y redistribución sigue pendiente. Este candidato todavía no tiene una versión pública. La planificación continua, los proveedores en la nube y la interfaz operativa en directo quedan fuera de esta compilación.

## Cola y panel local

Encola un objetivo local, procesa el siguiente con el proveedor determinista y exporta un panel de solo lectura. Si el proceso de verificación se interrumpe, otro proceso puede retomar la cola. Las verificaciones fallidas quedan en el historial.
```sh
python3 -m rebbeca --data-dir "$DATA" submit example settings.json enabled
python3 -m rebbeca --data-dir "$DATA" run-next
python3 -m rebbeca --data-dir "$DATA" status-html > "$DATA/status.html"
```


## API de estado local

Para servir el panel de solo lectura y `GET /api/v1/objectives`, crea un token aleatorio de tu instalación e inicia el proceso en primer plano. El servicio escucha en la interfaz local. Usa `operator` como usuario y el token generado como contraseña.

```sh
(umask 077; python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$DATA/operator.token")
python3 -m rebbeca --data-dir "$DATA" serve-status
```

## Apoya el proyecto

[![Apoya a REBBECA en Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-klortekhq-FFDD00?style=flat&logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/klortekhq)

Buy Me a Coffee es el canal oficial de KLØRTEK para donaciones voluntarias. Las aportaciones apoyan el desarrollo continuo de código abierto, las nuevas funciones, la infraestructura y el mantenimiento, la investigación y la innovación, las mejoras de seguridad y estabilidad, la documentación y la sostenibilidad del proyecto a largo plazo. REBBECA sigue siendo libre y de código abierto. Las aportaciones son opcionales y el acceso a las funciones es el mismo para todo el mundo.
