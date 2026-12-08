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
