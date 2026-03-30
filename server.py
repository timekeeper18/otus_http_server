#!/usr/bin/env python3
"""
Асинхронный HTTP сервер с использованием epoll
Основан на предоставленном примере, но с асинхронной обработкой
"""

import socket
import os
import sys
import signal
import select
from urllib.parse import unquote
from email.utils import formatdate

# Конфигурация сервера
HOST = '0.0.0.0'
PORT = 8080
DOCUMENT_ROOT = './www'  # Корневая папка для статических файлов

# MIME типы для различных расширений
MIME_TYPES = {
    '.html': 'text/html',
    '.htm': 'text/html',
    '.css': 'text/css',
    '.js': 'application/javascript',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.gif': 'image/gif',
    '.swf': 'application/x-shockwave-flash',
    '.txt': 'text/plain',
    '.ico': 'image/x-icon',
}


def get_mime_type(filepath):
    """Определение MIME типа по расширению файла"""
    ext = os.path.splitext(filepath)[1].lower()
    return MIME_TYPES.get(ext, 'application/octet-stream')


def get_http_date():
    """Получение HTTP формата даты"""
    return formatdate(timeval=None, localtime=False, usegmt=True)


def parse_request(request_data):
    """Парсинг HTTP запроса"""
    try:
        # Декодируем запрос
        request_str = request_data.decode('utf-8', errors='ignore')
        lines = request_str.split('\r\n')

        if not lines:
            return None, None, None

        # Парсим первую строку
        first_line = lines[0].split()
        if len(first_line) < 3:
            return None, None, None

        method = first_line[0].upper()
        path = unquote(first_line[1])  # Декодируем %XX
        version = first_line[2]

        return method, path, version
    except Exception:
        return None, None, None


def build_response(status_code, status_text, headers, body=b''):
    """Формирование HTTP ответа"""
    response_line = f'HTTP/1.1 {status_code} {status_text}\r\n'
    response = response_line.encode()

    for key, value in headers.items():
        response += f'{key}: {value}\r\n'.encode()

    response += b'\r\n'

    if body:
        response += body

    return response


def handle_request(method, path):
    """Обработка HTTP запроса"""
    # Проверяем метод
    print(path)
    if method not in ['GET', 'HEAD']:
        return build_response(405, 'Method Not Allowed', {
            'Allow': 'GET, HEAD'
        }, b'405 Method Not Allowed')

    # ===== КРИТИЧЕСКИ ВАЖНО: ПРОВЕРКА PATH TRAVERSAL =====
    # Сохраняем оригинальный путь для логирования
    original_path = path

    # Убираем ведущий слеш для обработки
    if path.startswith('/'):
        path = path[1:]

    # Пустой путь или '/' - обрабатываем как index.html
    if not path or path == '':
        path = 'index.html'

    # Проверяем каждый компонент пути на наличие '..'
    # Разбиваем путь на части
    path_components = path.split('/')
    print(path_components)
    # Проверяем каждый компонент
    for component in path_components:
        print(component)
        if component == '..':
            # Обнаружена попытка выйти из корневой директории
            return build_response(403, 'Forbidden', {}, b'403 Forbidden')

    # Формируем полный путь
    full_path = os.path.join(DOCUMENT_ROOT, path)

    # Получаем абсолютный путь
    try:
        abs_path = os.path.abspath(full_path)
        abs_root = os.path.abspath(DOCUMENT_ROOT)
        print(abs_path.startswith(abs_root))
        # Проверяем, что путь находится внутри корневой директории
        if not abs_path.startswith(abs_root):
            return build_response(403, 'Forbidden', {}, b'403 Forbidden')

        # Дополнительная проверка: убеждаемся, что нормализованный путь не содержит '..'
        # Это дополнительный уровень защиты
        normalized = os.path.normpath(full_path)
        if '..' in normalized.split(os.sep):
            return build_response(403, 'Forbidden', {}, b'403 Forbidden')

    except Exception as e:
        print(f"Ошибка при проверке пути: {e}")
        return build_response(403, 'Forbidden', {}, b'403 Forbidden')

    # Проверяем существование файла или директории
    if not os.path.exists(abs_path):
        return build_response(404, 'Not Found', {}, b'404 Not Found!')

    # Если это директория, добавляем index.html
    if os.path.isdir(abs_path):
        index_path = os.path.join(abs_path, 'index.html')
        if os.path.exists(index_path) and os.path.isfile(index_path):
            abs_path = index_path
        else:
            return build_response(404, 'Not Found', {}, b'404 Not Found')

    # Проверяем, что это файл
    if not os.path.isfile(abs_path):
        return build_response(403, 'Forbidden', {}, b'403 Forbidden')

    # Проверяем права доступа
    if not os.access(abs_path, os.R_OK):
        return build_response(403, 'Forbidden', {}, b'403 Forbidden')

    try:
        # Читаем файл
        with open(abs_path, 'rb') as f:
            body = f.read()

        # Получаем MIME тип
        content_type = get_mime_type(abs_path)

        # Формируем заголовки
        headers = {
            'Date': get_http_date(),
            'Server': 'AsyncHTTPServer/1.0',
            'Content-Length': str(len(body)),
            'Content-Type': content_type,
            'Connection': 'close'
        }

        # Для HEAD запроса возвращаем только заголовки
        if method == 'HEAD':
            return build_response(200, 'OK', headers, b'')
        else:
            return build_response(200, 'OK', headers, body)

    except Exception as e:
        print(f'Ошибка чтения файла {abs_path}: {e}')
        return build_response(403, 'Forbidden', {}, b'403 Forbidden')


def handle_client(client_socket, client_addr, request_data):
    """Обработка клиентского соединения"""
    try:
        # Парсим запрос
        method, path, version = parse_request(request_data)
        print(path)
        if method is None:
            response = build_response(400, 'Bad Request', {}, b'400 Bad Request')
            client_socket.send(response)
            return

        # Обрабатываем запрос
        response = handle_request(method, path)

        # Отправляем ответ
        client_socket.send(response)

        print(f'{client_addr[0]}:{client_addr[1]} - {method} {path} - {response[:20].decode()}')

    except Exception as e:
        print(f'Ошибка обработки клиента {client_addr}: {e}')
    finally:
        try:
            client_socket.close()
        except:
            pass


def is_safe_path(path, doc_root):
    """
    Проверка безопасности пути.
    Возвращает (safe, full_path) или (False, None) если путь небезопасен
    """
    # Защита от пустого пути
    if not path:
        return False, None

    # Нормализуем путь (убираем лишние слеши, обрабатываем . и ..)
    # Но делаем это безопасно
    normalized = os.path.normpath(path)

    # Проверяем на попытку выхода за пределы корня
    # Если после нормализации путь начинается с '..', это опасный запрос
    if normalized.startswith('..') or normalized == '..' or '/..' in normalized:
        return False, None

    # Получаем полный путь
    full_path = os.path.abspath(os.path.join(doc_root, normalized))
    abs_root = os.path.abspath(doc_root)

    # Проверяем, что путь находится внутри DOCUMENT_ROOT
    if not full_path.startswith(abs_root):
        return False, None

    return True, full_path

def start_server():
    """Запуск асинхронного сервера с использованием epoll"""
    # Проверяем наличие epoll
    if not hasattr(select, 'epoll'):
        print('epoll не поддерживается на этой системе')
        sys.exit(1)

    # Создаем серверный сокет
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((HOST, PORT))
    server_socket.listen(1000)
    server_socket.setblocking(False)

    print(f'Сервер запущен на {HOST}:{PORT}')
    print(f'DOCUMENT_ROOT: {os.path.abspath(DOCUMENT_ROOT)}')

    # Создаем epoll объект
    epoll = select.epoll()
    epoll.register(server_socket.fileno(), select.EPOLLIN)

    # Словарь для хранения данных клиентов
    clients = {}

    # Флаг для остановки сервера
    running = True

    # Обработчик сигналов
    def signal_handler(signum, frame):
        nonlocal running
        print(f'\nПолучен сигнал {signum}, остановка сервера...')
        running = False

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        while running:
            try:
                events = epoll.poll(timeout=1)

                for fd, event in events:
                    if fd == server_socket.fileno():
                        # Новое соединение
                        try:
                            client_socket, client_addr = server_socket.accept()
                            client_socket.setblocking(False)
                            client_fd = client_socket.fileno()

                            clients[client_fd] = {
                                'socket': client_socket,
                                'addr': client_addr,
                                'data': b''
                            }
                            epoll.register(client_fd, select.EPOLLIN)
                            print(f'Новое соединение от {client_addr[0]}:{client_addr[1]}')
                        except Exception as e:
                            print(f'Ошибка при принятии соединения: {e}')
                    else:
                        # Данные от клиента
                        if fd in clients:
                            client = clients[fd]

                            if event & select.EPOLLIN:
                                try:
                                    # Читаем данные
                                    chunk = client['socket'].recv(4096)

                                    if chunk:
                                        client['data'] += chunk

                                        # Проверяем, получили ли полный запрос
                                        if b'\r\n\r\n' in client['data']:
                                            # Обрабатываем запрос
                                            handle_client(
                                                client['socket'],
                                                client['addr'],
                                                client['data']
                                            )
                                            # Удаляем клиента из epoll и словаря
                                            try:
                                                epoll.unregister(fd)
                                            except:
                                                pass
                                            if fd in clients:
                                                del clients[fd]
                                    else:
                                        # Клиент закрыл соединение
                                        try:
                                            epoll.unregister(fd)
                                        except:
                                            pass
                                        client['socket'].close()
                                        if fd in clients:
                                            del clients[fd]

                                except socket.error as e:
                                    if e.errno == 11:  # EAGAIN/EWOULDBLOCK
                                        continue
                                    else:
                                        print(f'Ошибка чтения от клиента: {e}')
                                        try:
                                            epoll.unregister(fd)
                                        except:
                                            pass
                                        try:
                                            client['socket'].close()
                                        except:
                                            pass
                                        if fd in clients:
                                            del clients[fd]

                            if event & (select.EPOLLHUP | select.EPOLLERR):
                                # Ошибка или закрытие соединения
                                try:
                                    epoll.unregister(fd)
                                except:
                                    pass
                                try:
                                    client['socket'].close()
                                except:
                                    pass
                                if fd in clients:
                                    del clients[fd]

            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f'Ошибка в основном цикле: {e}')
                continue

    finally:
        # Закрываем все соединения
        print('Закрытие всех соединений...')
        for fd, client in list(clients.items()):
            try:
                if fd in clients:
                    epoll.unregister(fd)
                client['socket'].close()
            except:
                pass

        epoll.close()
        server_socket.close()
        print('Сервер остановлен')


def main():
    """Главная функция"""
    global DOCUMENT_ROOT, HOST, PORT

    # Парсинг аргументов командной строки
    args = sys.argv[1:]

    i = 0
    while i < len(args):
        if args[i] == '-r' and i + 1 < len(args):
            DOCUMENT_ROOT = args[i + 1]
            i += 2
        elif args[i] == '-p' and i + 1 < len(args):
            try:
                PORT = int(args[i + 1])
                i += 2
            except ValueError:
                print('Ошибка: порт должен быть числом')
                sys.exit(1)
        elif args[i] == '-a' and i + 1 < len(args):
            HOST = args[i + 1]
            i += 2
        elif args[i] == '-h' or args[i] == '--help':
            print('Использование: python3 server.py [-r DOCUMENT_ROOT] [-p PORT] [-a ADDRESS]')
            print('  -r DOCUMENT_ROOT  Корневая директория для файлов (по умолчанию: ./www)')
            print('  -p PORT           Порт для прослушивания (по умолчанию: 8080)')
            print('  -a ADDRESS        Адрес для привязки (по умолчанию: localhost)')
            sys.exit(0)
        else:
            i += 1

    # Проверяем существование DOCUMENT_ROOT
    if not os.path.exists(DOCUMENT_ROOT):
        print(f'Ошибка: DOCUMENT_ROOT "{DOCUMENT_ROOT}" не существует')
        sys.exit(1)

    # Запускаем сервер
    start_server()


if __name__ == '__main__':
    main()