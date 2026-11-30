# "Paquete de despliegue": los archivos de infra de un commit, publicados como imagen.
# El VPS lo extrae con deploy.sh; así el VPS no necesita git ni acceso al repo.
FROM scratch
COPY compose/ /compose/
COPY vps/bin/ /bin-vps/
