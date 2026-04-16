import pytest
from unittest.mock import MagicMock, patch
import psutil


@pytest.fixture(autouse=True)
def mock_psutil():
    with patch("psutil.process_iter") as mock_process_iter, \
         patch("psutil.Process") as mock_process, \
         patch("psutil.cpu_percent") as mock_cpu_percent, \
         patch("psutil.virtual_memory") as mock_virtual_memory, \
         patch("psutil.disk_io_counters") as mock_disk_io:
        
        mock_proc1 = MagicMock()
        mock_proc1.info = {
            'pid': 1001,
            'name': 'chrome.exe',
            'cpu_percent': 45.5,
            'memory_percent': 12.3,
            'create_time': 1600000000.0,
            'status': 'running'
        }
        
        mock_proc2 = MagicMock()
        mock_proc2.info = {
            'pid': 1002,
            'name': 'python.exe',
            'cpu_percent': 20.0,
            'memory_percent': 8.5,
            'create_time': 1600000100.0,
            'status': 'running'
        }
        
        mock_proc3 = MagicMock()
        mock_proc3.info = {
            'pid': 1003,
            'name': 'node.exe',
            'cpu_percent': 30.0,
            'memory_percent': 15.0,
            'create_time': 1600000200.0,
            'status': 'running'
        }
        
        mock_process_iter.return_value = [mock_proc1, mock_proc2, mock_proc3]
        
        mock_proc_detail = MagicMock()
        mock_proc_detail.pid = 1001
        mock_proc_detail.name.return_value = 'chrome.exe'
        mock_proc_detail.cpu_percent.return_value = 45.5
        mock_proc_detail.memory_percent.return_value = 12.3
        mock_proc_detail.create_time.return_value = 1600000000.0
        mock_proc_detail.status.return_value = 'running'
        mock_proc_detail.num_threads.return_value = 25
        
        mock_file1 = MagicMock()
        mock_file1.path = '/path/to/file1.txt'
        mock_file2 = MagicMock()
        mock_file2.path = '/path/to/file2.txt'
        mock_proc_detail.open_files.return_value = [mock_file1, mock_file2]
        
        mock_conn1 = MagicMock()
        mock_conn1.fd = 100
        mock_conn1.family = 'AF_INET'
        mock_conn1.type = 'SOCK_STREAM'
        mock_conn1.laddr = MagicMock(ip='127.0.0.1', port=8080)
        mock_conn1.raddr = MagicMock(ip='192.168.1.1', port=443)
        mock_conn1.status = 'ESTABLISHED'
        mock_proc_detail.connections.return_value = [mock_conn1]
        
        mock_mem = MagicMock()
        mock_mem.rss = 1024 * 1024 * 100
        mock_mem.vms = 1024 * 1024 * 200
        mock_proc_detail.memory_info.return_value = mock_mem
        
        def get_process_side_effect(pid):
            if pid == 9999:
                raise psutil.NoSuchProcess(pid)
            return mock_proc_detail
        
        mock_process.side_effect = get_process_side_effect
        
        mock_cpu_percent.return_value = 50.0
        
        mock_mem = MagicMock()
        mock_mem.percent = 60.0
        mock_virtual_memory.return_value = mock_mem
        
        mock_disk = MagicMock()
        mock_disk.read_bytes = 1000
        mock_disk.write_bytes = 2000
        mock_disk_io.return_value = mock_disk
        
        yield {
            'process_iter': mock_process_iter,
            'Process': mock_process,
            'cpu_percent': mock_cpu_percent,
            'virtual_memory': mock_virtual_memory,
            'disk_io_counters': mock_disk_io,
            'processes': [mock_proc1, mock_proc2, mock_proc3]
        }
