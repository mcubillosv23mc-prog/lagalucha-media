"""Bloqueo de red: solo permite conexiones al propio PC (loopback).

Se activa al iniciar la app. Cualquier intento de conectarse a una IP o
dominio que no sea local lanza un error, así que nada puede salir a internet
desde este proceso (ni por error de configuración ni por una librería).
"""
import ipaddress
import socket

_orig_connect = socket.socket.connect
_orig_connect_ex = socket.socket.connect_ex


def _es_local(addr) -> bool:
    if not isinstance(addr, tuple):          # sockets Unix: locales
        return True
    host = addr[0]
    if host in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False                          # nombre de dominio => bloqueado


def _bloquear(addr):
    raise ConnectionRefusedError(
        f"BLOQUEADO: este programa solo trabaja en local. Destino no permitido: {addr}")


def _connect(self, addr):
    if not _es_local(addr):
        _bloquear(addr)
    return _orig_connect(self, addr)


def _connect_ex(self, addr):
    if not _es_local(addr):
        _bloquear(addr)
    return _orig_connect_ex(self, addr)


def activar():
    socket.socket.connect = _connect
    socket.socket.connect_ex = _connect_ex
