#!/usr/bin/env python3
"""
Простой скрипт для тестирования сервера
"""

import requests
import time
import sys


def test_server():
    """Тестирование сервера"""
    base_url = 'http://localhost:8080'

    print('=' * 60)
    print('ТЕСТИРОВАНИЕ HTTP СЕРВЕРА')
    print('=' * 60)

    # Тест 1: GET запрос к корню
    print('\n1. GET запрос к корню (/index.html)')
    try:
        response = requests.get(base_url + '/')
        print(f'   Код: {response.status_code}')
        print(f'   Content-Type: {response.headers.get("Content-Type")}')
        print(f'   Длина: {len(response.content)} байт')
        print('   ✓ Успешно' if response.status_code == 200 else '   ✗ Ошибка')
    except Exception as e:
        print(f'   ✗ Ошибка: {e}')

    # Тест 2: GET запрос к существующему файлу
    print('\n2. GET запрос к существующему файлу')
    try:
        response = requests.get(base_url + '/index.html')
        print(f'   Код: {response.status_code}')
        print('   ✓ Успешно' if response.status_code == 200 else '   ✗ Ошибка')
    except Exception as e:
        print(f'   ✗ Ошибка: {e}')

    # Тест 3: GET запрос к несуществующему файлу (404)
    print('\n3. GET запрос к несуществующему файлу')
    try:
        response = requests.get(base_url + '/nonexistent.html')
        print(f'   Код: {response.status_code} (ожидается 404)')
        print('   ✓ Успешно' if response.status_code == 404 else '   ✗ Ошибка')
    except Exception as e:
        print(f'   ✗ Ошибка: {e}')

    # Тест 4: HEAD запрос
    print('\n4. HEAD запрос')
    try:
        response = requests.head(base_url + '/index.html')
        print(f'   Код: {response.status_code}')
        print(f'   Content-Type: {response.headers.get("Content-Type")}')
        print(f'   Content-Length: {response.headers.get("Content-Length")}')
        print(f'   Тело пустое: {len(response.content) == 0}')
        print('   ✓ Успешно' if response.status_code == 200 else '   ✗ Ошибка')
    except Exception as e:
        print(f'   ✗ Ошибка: {e}')

    # Тест 5: POST запрос (должен вернуть 405)
    print('\n5. POST запрос (неподдерживаемый метод)')
    try:
        response = requests.post(base_url + '/')
        print(f'   Код: {response.status_code} (ожидается 405)')
        print('   ✓ Успешно' if response.status_code == 405 else '   ✗ Ошибка')
    except Exception as e:
        print(f'   ✗ Ошибка: {e}')

    # Тест 6: Проверка обязательных заголовков
    print('\n6. Проверка обязательных заголовков')
    try:
        response = requests.get(base_url + '/')
        required_headers = ['Date', 'Server', 'Content-Length', 'Content-Type', 'Connection']

        for header in required_headers:
            if header in response.headers:
                print(f'   ✓ {header}: {response.headers[header]}')
            else:
                print(f'   ✗ {header}: отсутствует')
    except Exception as e:
        print(f'   ✗ Ошибка: {e}')

    # Тест 7: Проверка обработки URL-encoded символов
    print('\n7. Проверка обработки URL-encoded символов')
    try:
        # Создаем тестовый файл с пробелом
        import os
        with open('./www/test file.html', 'w') as f:
            f.write('<html><body><h1>Test File with Space</h1></body></html>')

        response = requests.get(base_url + '/test%20file.html')
        print(f'   Запрос /test%20file.html -> код {response.status_code}')
        print('   ✓ Успешно' if response.status_code == 200 else '   ✗ Ошибка')
    except Exception as e:
        print(f'   ✗ Ошибка: {e}')

    # Тест 8: Проверка path traversal (безопасность)
    print('\n8. Проверка защиты от path traversal')
    try:
        response = requests.get(base_url + '/../etc/passwd')
        print(f'   Запрос /../etc/passwd -> код {response.text}')
        print('   ✓ Успешно' if response.status_code == 403 else '   ✗ Ошибка')
    except Exception as e:
        print(f'   ✗ Ошибка: {e}')

    print('\n' + '=' * 60)
    print('ТЕСТИРОВАНИЕ ЗАВЕРШЕНО')
    print('=' * 60)


if __name__ == '__main__':
    # Создаем тестовую директорию и файлы
    import os

    os.makedirs('./www', exist_ok=True)

    # Создаем index.html
    with open('./www/index.html', 'w') as f:
        f.write('''<!DOCTYPE html>
<html>
<head><title>Test Page</title></head>
<body>
<h1>Test Page</h1>
<p>HTTP Server is working!</p>
</body>
</html>''')

    test_server()