#!/usr/bin/env python3
"""
Нагрузочное тестирование HTTP сервера с тестом на латентность
"""

import threading
import time
import requests
import statistics
import sys
import subprocess
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Tuple
import argparse
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class LoadTester:
    """Класс для нагрузочного тестирования"""

    def __init__(self, base_url: str = 'http://localhost:8080'):
        self.base_url = base_url
        self.results = []

    def test_single_request(self, path: str) -> Tuple[int, float, bool]:
        """Выполнение одного запроса"""
        start_time = time.time()
        try:
            response = requests.get(f"{self.base_url}{path}", timeout=5)
            elapsed = time.time() - start_time
            return response.status_code, elapsed, True
        except Exception as e:
            elapsed = time.time() - start_time
            return 0, elapsed, False

    def test_concurrent_requests(self, path: str, num_requests: int, num_threads: int):
        """Тестирование с параллельными запросами"""
        logger.info(f"Тестирование {path} с {num_requests} запросами, {num_threads} потоками")

        results = []
        with ThreadPoolExecutor(max_workers=num_threads) as executor:
            futures = [executor.submit(self.test_single_request, path)
                       for _ in range(num_requests)]

            for future in as_completed(futures):
                results.append(future.result())

        return self.analyze_results(results)

    def analyze_results(self, results: List[Tuple[int, float, bool]]) -> dict:
        """Анализ результатов тестирования"""
        total = len(results)
        successful = sum(1 for _, _, success in results if success)
        failed = total - successful

        times = [t for _, t, success in results if success]

        stats = {
            'total_requests': total,
            'successful': successful,
            'failed': failed,
            'success_rate': (successful / total * 100) if total > 0 else 0,
            'avg_time': statistics.mean(times) if times else 0,
            'min_time': min(times) if times else 0,
            'max_time': max(times) if times else 0,
            'std_dev': statistics.stdev(times) if len(times) > 1 else 0,
        }

        # Анализ кодов ответа
        status_codes = {}
        for code, _, success in results:
            if code > 0:
                status_codes[code] = status_codes.get(code, 0) + 1

        stats['status_codes'] = status_codes

        return stats

    def test_stability(self, path: str, duration_seconds: int, requests_per_second: int):
        """Тестирование стабильности в течение времени"""
        logger.info(f"Тестирование стабильности: {duration_seconds} сек, {requests_per_second} запросов/сек")

        end_time = time.time() + duration_seconds
        results = []
        request_count = 0

        while time.time() < end_time:
            batch_start = time.time()

            # Отправляем пачку запросов
            with ThreadPoolExecutor(max_workers=requests_per_second) as executor:
                futures = [executor.submit(self.test_single_request, path)
                           for _ in range(requests_per_second)]

                for future in as_completed(futures):
                    results.append(future.result())
                    request_count += 1

            # Ждем, чтобы сохранить желаемую частоту
            elapsed = time.time() - batch_start
            if elapsed < 1.0:
                time.sleep(1.0 - elapsed)

        return self.analyze_results(results), request_count

    def test_latency_ab(self, path: str, total_requests: int = 50000, concurrency: int = 100):
        """
        Тест на латентность с использованием Apache Bench (ab)
        Соответствует тесту из http-test-suite: ab -n 50000 -c 100 -r http://localhost:8080/
        """
        logger.info(f"Тест на латентность с ab: {total_requests} запросов, {concurrency} параллельных")

        # Проверяем наличие ab
        try:
            subprocess.run(['ab', '-V'], capture_output=True, check=False)
        except FileNotFoundError:
            logger.error("Apache Bench (ab) не установлен. Установите: sudo apt-get install apache2-utils")
            return None

        # Формируем URL
        url = f"{self.base_url}{path}"

        # Запускаем ab
        cmd = [
            'ab',
            '-n', str(total_requests),
            '-c', str(concurrency),
            '-r',  # Не выходить при ошибках
            '-q',  # Тихий режим
            url
        ]

        logger.info(f"Запуск: {' '.join(cmd)}")

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

            if result.returncode != 0:
                logger.error(f"ab завершился с ошибкой: {result.stderr}")
                return None

            # Парсим вывод ab
            return self.parse_ab_output(result.stdout)

        except subprocess.TimeoutExpired:
            logger.error("Тест ab превысил таймаут 5 минут")
            return None
        except Exception as e:
            logger.error(f"Ошибка при запуске ab: {e}")
            return None

    def parse_ab_output(self, output: str) -> dict:
        """Парсинг вывода Apache Bench"""
        stats = {}

        lines = output.split('\n')
        for line in lines:
            # Server Software
            if 'Server Software:' in line:
                stats['server'] = line.split(':', 1)[1].strip()
            # Server Hostname
            elif 'Server Hostname:' in line:
                stats['hostname'] = line.split(':', 1)[1].strip()
            # Server Port
            elif 'Server Port:' in line:
                stats['port'] = line.split(':', 1)[1].strip()
            # Document Path
            elif 'Document Path:' in line:
                stats['path'] = line.split(':', 1)[1].strip()
            # Concurrency Level
            elif 'Concurrency Level:' in line:
                stats['concurrency'] = int(line.split(':', 1)[1].strip())
            # Time taken for tests
            elif 'Time taken for tests:' in line:
                stats['total_time'] = float(line.split(':', 1)[1].strip().split()[0])
            # Complete requests
            elif 'Complete requests:' in line:
                stats['complete_requests'] = int(line.split(':', 1)[1].strip())
            # Failed requests
            elif 'Failed requests:' in line:
                stats['failed_requests'] = int(line.split(':', 1)[1].strip())
            # Requests per second
            elif 'Requests per second:' in line:
                stats['rps'] = float(line.split(':', 1)[1].strip().split()[0])
            # Time per request (mean)
            elif 'Time per request:' in line and 'mean' in line:
                if 'Time per request:' in line and 'across all concurrent requests' not in line:
                    stats['avg_time_per_request'] = float(line.split(':', 1)[1].strip().split()[0])
            # Transfer rate
            elif 'Transfer rate:' in line:
                stats['transfer_rate'] = line.split(':', 1)[1].strip()
            # 50% response time
            elif '50%' in line and line.strip().startswith('50%'):
                parts = line.split()
                if len(parts) >= 2:
                    stats['percentile_50'] = float(parts[1])
            # 90% response time
            elif '90%' in line and line.strip().startswith('90%'):
                parts = line.split()
                if len(parts) >= 2:
                    stats['percentile_90'] = float(parts[1])
            # 95% response time
            elif '95%' in line and line.strip().startswith('95%'):
                parts = line.split()
                if len(parts) >= 2:
                    stats['percentile_95'] = float(parts[1])
            # 99% response time
            elif '99%' in line and line.strip().startswith('99%'):
                parts = line.split()
                if len(parts) >= 2:
                    stats['percentile_99'] = float(parts[1])

        # Вычисляем RPS и среднюю латентность
        if 'total_time' in stats and 'complete_requests' in stats:
            stats['calculated_rps'] = stats['complete_requests'] / stats['total_time']

        return stats


def run_tests():
    """Запуск всех тестов"""
    tester = LoadTester()

    print("=" * 80)
    print("НАГРУЗОЧНОЕ ТЕСТИРОВАНИЕ HTTP СЕРВЕРА")
    print("=" * 80)

    # Тест 1: Базовый запрос
    print("\n1. Тест базового запроса (200 OK)")
    result = tester.test_concurrent_requests('/index.html', 100, 10)
    print(f"   Успешность: {result['success_rate']:.1f}%")
    print(f"   Среднее время: {result['avg_time'] * 1000:.2f} мс")
    print(f"   Коды ответа: {result['status_codes']}")

    # Тест 2: Запрос несуществующего файла (404)
    print("\n2. Тест 404 (несуществующий файл)")
    result = tester.test_concurrent_requests('/nonexistent.html', 50, 10)
    print(f"   Успешность: {result['success_rate']:.1f}%")
    print(f"   Коды 404: {result['status_codes'].get(404, 0)}")

    # Тест 3: Запрос с неправильным методом (должен быть 405)
    print("\n3. Тест 405 (неправильный метод)")
    try:
        response = requests.post('http://localhost:8080/', timeout=5)
        print(f"   Код ответа: {response.status_code} (ожидается 405)")
    except Exception as e:
        print(f"   Ошибка: {e}")

    # Тест 4: Высокая нагрузка
    print("\n4. Тест высокой нагрузки (1000 запросов, 50 потоков)")
    result = tester.test_concurrent_requests('/index.html', 1000, 50)
    print(f"   Успешность: {result['success_rate']:.1f}%")
    print(f"   Среднее время: {result['avg_time'] * 1000:.2f} мс")
    print(f"   Минимальное время: {result['min_time'] * 1000:.2f} мс")
    print(f"   Максимальное время: {result['max_time'] * 1000:.2f} мс")
    if 'std_dev' in result:
        print(f"   Стандартное отклонение: {result['std_dev'] * 1000:.2f} мс")

    # Тест 5: Тест стабильности
    print("\n5. Тест стабильности (10 секунд, 100 запросов/сек)")
    result, total = tester.test_stability('/index.html', 10, 100)
    print(f"   Всего запросов: {total}")
    print(f"   Успешность: {result['success_rate']:.1f}%")
    print(f"   Среднее время: {result['avg_time'] * 1000:.2f} мс")

    # Тест 6: Проверка Content-Type для разных типов файлов
    print("\n6. Проверка Content-Type")
    test_files = [
        ('/test.html', 'text/html'),
        ('/test.css', 'text/css'),
        ('/test.js', 'application/javascript'),
        ('/test.jpg', 'image/jpeg'),
        ('/test.png', 'image/png'),
    ]

    for path, expected_type in test_files:
        try:
            response = requests.get(f"http://localhost:8080{path}", timeout=5)
            content_type = response.headers.get('Content-Type', '')
            if expected_type in content_type:
                print(f"   ✓ {path}: {content_type}")
            else:
                print(f"   ✗ {path}: ожидался {expected_type}, получен {content_type}")
        except Exception as e:
            print(f"   ✗ {path}: Ошибка - {e}")

    # Тест 7: Проверка обязательных заголовков
    print("\n7. Проверка обязательных заголовков")
    try:
        response = requests.get('http://localhost:8080/', timeout=5)
        required_headers = ['Date', 'Server', 'Content-Length', 'Content-Type', 'Connection']

        for header in required_headers:
            if header in response.headers:
                print(f"   ✓ {header}: {response.headers[header]}")
            else:
                print(f"   ✗ {header}: отсутствует")

    except Exception as e:
        print(f"   Ошибка: {e}")

    # Тест 8: Проверка обработки %XX и пробелов
    print("\n8. Проверка обработки URL-encoded символов")
    try:
        response = requests.get('http://localhost:8080/test%20file.html', timeout=5)
        print(f"   Запрос /test%20file.html -> код {response.status_code}")
        print("   ✓ Успешно" if response.status_code == 200 else "   ✗ Ошибка")
    except Exception as e:
        print(f"   Ошибка: {e}")

    # Тест 9: Проверка защиты от path traversal
    print("\n9. Проверка защиты от path traversal")
    try:
        response = requests.get('http://localhost:8080/../etc/passwd', timeout=5)
        print(f"   Запрос /../etc/passwd -> код {response.status_code}")
        print(
            "   ✓ Успешно (403)" if response.status_code == 403 else f"   ✗ Ожидался 403, получен {response.status_code}")
    except Exception as e:
        print(f"   Ошибка: {e}")

    # Тест 10: ТЕСТ НА ЛАТЕНТНОСТЬ С APACHE BENCH (ab)
    print("\n" + "=" * 80)
    print("10. ТЕСТ НА ЛАТЕНТНОСТЬ (Apache Bench - ab)")
    print("    Команда: ab -n 50000 -c 100 -r http://localhost:8080/")
    print("=" * 80)

    result = tester.test_latency_ab('/', total_requests=50000, concurrency=100)

    if result:
        print("\n   Результаты теста на латентность:")
        print(f"   Сервер: {result.get('server', 'N/A')}")
        print(f"   Всего запросов: {result.get('complete_requests', 0)}")
        print(f"   Ошибок: {result.get('failed_requests', 0)}")
        print(f"   Общее время: {result.get('total_time', 0):.2f} сек")
        print(f"   Запросов в секунду: {result.get('rps', 0):.2f} req/sec")
        print(f"   Среднее время на запрос: {result.get('avg_time_per_request', 0):.2f} мс")

        # Перцентили
        if 'percentile_50' in result:
            print(f"\n   Распределение времени ответа:")
            print(f"   50-й перцентиль: {result['percentile_50']:.2f} мс")
        if 'percentile_90' in result:
            print(f"   90-й перцентиль: {result['percentile_90']:.2f} мс")
        if 'percentile_95' in result:
            print(f"   95-й перцентиль: {result['percentile_95']:.2f} мс")
        if 'percentile_99' in result:
            print(f"   99-й перцентиль: {result['percentile_99']:.2f} мс")

        # Оценка производительности
        print("\n   Оценка производительности:")
        rps = result.get('rps', 0)
        if rps > 5000:
            print(f"   🚀 Отлично! {rps:.0f} RPS - высокая производительность")
        elif rps > 2000:
            print(f"   ✅ Хорошо! {rps:.0f} RPS - приемлемая производительность")
        elif rps > 500:
            print(f"   ⚠️ Средне. {rps:.0f} RPS - можно улучшить")
        else:
            print(f"   ❌ Низкая производительность. {rps:.0f} RPS - требуется оптимизация")

        avg_latency = result.get('avg_time_per_request', 0)
        if avg_latency < 10:
            print(f"   🚀 Отличная латентность: {avg_latency:.2f} мс")
        elif avg_latency < 50:
            print(f"   ✅ Хорошая латентность: {avg_latency:.2f} мс")
        elif avg_latency < 200:
            print(f"   ⚠️ Средняя латентность: {avg_latency:.2f} мс")
        else:
            print(f"   ❌ Высокая латентность: {avg_latency:.2f} мс")
    else:
        print("\n   ❌ Тест на латентность не выполнен")
        print("   Убедитесь, что Apache Bench (ab) установлен:")
        print("   sudo apt-get install apache2-utils  # Debian/Ubuntu")
        print("   sudo yum install httpd-tools         # RHEL/CentOS")

    print("\n" + "=" * 80)
    print("ТЕСТИРОВАНИЕ ЗАВЕРШЕНО")
    print("=" * 80)


if __name__ == '__main__':
    # Проверка наличия библиотек для тестирования
    try:
        import requests
    except ImportError:
        print("Установите requests: pip install requests")
        sys.exit(1)

    run_tests()