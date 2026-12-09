# Retención Docker de Super Chat Manager

Esta fase es **solo de lectura**. Consulta las imágenes propias del servidor
de chat. No realiza despliegues, etiquetas, borrados ni copias de datos.

    python3 -B scripts/report-retention.py --compose-file /ruta/activa/docker-compose.yml
    python3 -B scripts/test-report-retention.py

- Verifica la identidad y la salud de la aplicación y Redis. Redis es una
  dependencia comprobada, no parte de la retención.
- Toma el ID real del contenedor, no el que señala `latest`, y cuenta hasta
  tres imágenes anteriores distintas identificadas mediante etiquetas UTC
  `retention-YYYYMMDDTHHMMSSZ`. Un alias no cuenta como otra versión.
- Detecta diferencias entre la huella del contenedor y el Compose activo
  suministrado. Si hay diferencias, no debe automatizarse la recreación.
- El excedente solo se enumera para revisión. Los datos, Redis, sus
  volúmenes, la caché compartida y las imágenes de otros servicios se excluyen.

## Antes de automatizar

1. Mantener el Compose vigente separado del checkout de trabajo. Si el límite
   de memoria u otra opción es propia del VPS, documentarla y conservarla
   explícitamente antes de cambiar el contenedor.
2. Preservar y comprobar el ID exacto de la imagen actual. Ensayar el arranque
   y la reversión con un Redis desechable y datos y credenciales sintéticos,
   sin reutilizar chats, webhooks, configuración ni volúmenes reales.
3. Validar la salud y las rutas del widget a través del proxy, sin cambiar
   Nginx ni reiniciar Redis. Solo después registrar y comparar las imágenes
   antes y después de un despliegue aprobado. No habilitar borrado automático.

## Límite del VPS

El archivo base conserva **256 MiB** para otras instalaciones. El override
explícito `docker-compose.vps.yml` establece **512 MiB** solo para la app.
La configuración combinada coincide con el Compose local ya ajustado sin
cambiar Redis. El CI vuelve a comparar ambos modelos con una configuración
ficticia: rechaza cambios a Redis, puertos, volúmenes u otras opciones.

    python3 -B scripts/test-compose-vps.py

Para verificar el modelo del VPS antes de un despliegue autorizado, sin
imprimir las variables de entorno:

    docker compose -p super-chat-manager -f docker-compose.yml -f docker-compose.vps.yml config --format json \
      | jq -e '.services["super-chat-manager"].deploy.resources.limits.memory | tonumber == 536870912'

El informe compara con el contenedor la huella de la configuración **resuelta**.
Compose 2.40.3 omite los valores de los archivos de entorno del servicio al
ejecutar hash directamente (véase [docker/compose#14001](https://github.com/docker/compose/issues/14001)).
Para que la comparación sí detecte cambios en esas variables, el informe
resuelve el modelo y lo pasa por entrada estándar a Compose: no guarda ni
imprime los valores. Si falla la resolución, no usa una huella incompleta.

En el VPS, indica los archivos activos en el mismo orden que en el despliegue:

    python3 -B scripts/report-retention.py --compose-file docker-compose.yml       --compose-override ~/.config/super-chat-manager/docker-compose.vps.yml

Una diferencia real sigue bloqueando la automatización. Este informe no borra
imágenes incluso si las huellas coinciden.
