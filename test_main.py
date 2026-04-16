import pytest
import asyncio
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from httpx import AsyncClient
import psutil
from datetime import datetime

from main import app, MAX_DATA_POINTS

client = TestClient(app)

@pytest.fixture
def mock_processes():
    proc1 = Mock()
    proc1.info = {
        'pid': 1,
        'name': 'test_process1.exe',
        'cpu_percent': 80.5,
        'memory_percent': 40.2,
        'create_time': 1620000000.0,
        'status': 'running'
    }
    proc1.name.return_value = 'test_process1.exe'
    proc1.pid = 1
    proc1.cpu_percent.return_value = 80.5
    proc1.memory_percent.return_value = 40.2
    proc1.create_time.return_value = 1620000000.0
    proc1.status.return_value = 'running'
    proc1.num_threads.return_value = 10
    proc1.open_files.return_value = [Mock(path='C:\\test\\file1.txt'), Mock(path='C:\\test\\file2.txt')]
    
    conn1 = Mock()
    conn1.fd = 100
    conn1.family = 'AF_INET'
    conn1.type = 'SOCK_STREAM'
    conn1.laddr = Mock(ip='127.0.0.1', port=8080)
    conn1.raddr = Mock(ip='192.168.1.1', port=443)
    conn1.status = 'ESTABLISHED'
    proc1.connections.return_value = [conn1]
    
    mem1 = Mock()
    mem1.rss = 1024 * 1024 * 100
    mem1.vms = 1024 * 1024 * 200
    proc1.memory_info.return_value = mem1
    proc1.terminate = Mock()

    proc2 = Mock()
    proc2.info = {
        'pid': 2,
        'name': 'another_process.exe',
        'cpu_percent': 50.2,
        'memory_percent': 60.5,
        'create_time': 1620000100.0,
        'status': 'running'
    }
    proc2.name.return_value = 'another_process.exe'
    proc2.pid = 2
    proc2.cpu_percent.return_value = 50.2
    proc2.memory_percent.return_value = 60.5
    proc2.create_time.return_value = 1620000100.0
    proc2.status.return_value = 'running'
    proc2.num_threads.return_value = 5
    proc2.open_files.return_value = []
    proc2.connections.return_value = []
    mem2 = Mock()
    mem2.rss = 1024 * 1024 * 200
    mem2.vms = 1024 * 1024 * 400
    proc2.memory_info.return_value = mem2
    proc2.terminate = Mock()

    proc3 = Mock()
    proc3.info = {
        'pid': 3,
        'name': 'test_process3.exe',
        'cpu_percent': 30.1,
        'memory_percent': 20.3,
        'create_time': 1620000200.0,
        'status': 'running'
    }
    proc3.name.return_value = 'test_process3.exe'
    proc3.pid = 3
    proc3.cpu_percent.return_value = 30.1
    proc3.memory_percent.return_value = 20.3
    proc3.create_time.return_value = 1620000200.0
    proc3.status.return_value = 'running'
    proc3.terminate = Mock()

    return [proc1, proc2, proc3]

@pytest.fixture
def mock_psutil(mock_processes):
    with patch('psutil.process_iter') as mock_process_iter:
        mock_process_iter.return_value = mock_processes
        
        with patch('psutil.Process') as mock_process:
            def get_process(pid):
                for proc in mock_processes:
                    if proc.pid == pid:
                        return proc
                raise psutil.NoSuchProcess(pid)
            mock_process.side_effect = get_process
            
            with patch('psutil.cpu_percent', return_value=50.0):
                with patch('psutil.virtual_memory') as mock_virtual_mem:
                    mock_mem = Mock()
                    mock_mem.percent = 75.5
                    mock_virtual_mem.return_value = mock_mem
                    
                    with patch('psutil.disk_io_counters') as mock_disk_io:
                        mock_disk1 = Mock()
                        mock_disk1.read_bytes = 1000
                        mock_disk1.write_bytes = 2000
                        mock_disk2 = Mock()
                        mock_disk2.read_bytes = 2000
                        mock_disk2.write_bytes = 4000
                        mock_disk_io.side_effect = [mock_disk1, mock_disk2]
                        
                        with patch('time.time', side_effect=[1620000000.0, 1620000001.0]):
                            with patch('datetime.datetime') as mock_datetime:
                                mock_dt = Mock()
                                mock_dt.now.return_value.strftime.return_value = "12:00:00"
                                mock_datetime.return_value = mock_dt
                                
                                yield

@pytest.mark.asyncio
async def test_list_processes_default_sort(mock_psutil):
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.get("/api/processes")
        assert response.status_code == 200
        data = response.json()
        assert "processes" in data
        processes = data["processes"]
        assert len(processes) == 3
        assert processes[0]["pid"] == 1
        assert processes[0]["cpu_percent"] == 80.5
        assert processes[1]["pid"] == 2
        assert processes[1]["cpu_percent"] == 50.2
        assert processes[2]["pid"] == 3
        assert processes[2]["cpu_percent"] == 30.1

@pytest.mark.asyncio
async def test_list_processes_sort_by_memory(mock_psutil):
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.get("/api/processes?sort_by=memory")
        assert response.status_code == 200
        data = response.json()
        processes = data["processes"]
        assert len(processes) == 3
        assert processes[0]["pid"] == 2
        assert processes[0]["memory_percent"] == 60.5
        assert processes[1]["pid"] == 1
        assert processes[1]["memory_percent"] == 40.2
        assert processes[2]["pid"] == 3
        assert processes[2]["memory_percent"] == 20.3

@pytest.mark.asyncio
async def test_list_processes_search(mock_psutil):
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.get("/api/processes?search=test_process")
        assert response.status_code == 200
        data = response.json()
        processes = data["processes"]
        assert len(processes) == 2
        pids = [p["pid"] for p in processes]
        assert 1 in pids
        assert 3 in pids
        assert 2 not in pids

@pytest.mark.asyncio
async def test_list_processes_search_case_insensitive(mock_psutil):
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.get("/api/processes?search=TEST_PROCESS")
        assert response.status_code == 200
        data = response.json()
        processes = data["processes"]
        assert len(processes) == 2

@pytest.mark.asyncio
async def test_get_process_detail_existing(mock_psutil):
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.get("/api/processes/1")
        assert response.status_code == 200
        data = response.json()
        assert data["pid"] == 1
        assert data["name"] == "test_process1.exe"
        assert data["cpu_percent"] == 80.5
        assert data["memory_percent"] == 40.2
        assert data["num_threads"] == 10
        assert len(data["open_files"]) == 2
        assert len(data["connections"]) == 1
        assert data["connections"][0]["local_addr"] == "127.0.0.1:8080"
        assert data["connections"][0]["remote_addr"] == "192.168.1.1:443"
        assert data["memory_info"]["rss_mb"] == 100.0
        assert data["memory_info"]["vms_mb"] == 200.0

@pytest.mark.asyncio
async def test_get_process_detail_not_found(mock_psutil):
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.get("/api/processes/999")
        assert response.status_code == 404
        assert "Process not found" in response.json()["detail"]

@pytest.mark.asyncio
async def test_kill_process_success(mock_psutil, mock_processes):
    proc1 = mock_processes[0]
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.post("/api/processes/1/kill")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert "terminated" in data["message"]
        proc1.terminate.assert_called_once()

@pytest.mark.asyncio
async def test_kill_process_not_found(mock_psutil):
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.post("/api/processes/999/kill")
        assert response.status_code == 404
        assert "Process not found or access denied" in response.json()["detail"]

def test_websocket_connection(mock_psutil):
    with client.websocket_connect("/ws") as websocket:
        data = websocket.receive_json()
        assert "system" in data
        assert "history" in data
        assert "processes" in data
        
        assert data["system"]["cpu_percent"] == 50.0
        assert data["system"]["memory_percent"] == 75.5
        assert isinstance(data["system"]["disk_read_bytes_per_sec"], (int, float))
        assert isinstance(data["system"]["disk_write_bytes_per_sec"], (int, float))
        
        assert len(data["processes"]) > 0
        assert data["processes"][0]["pid"] == 1
        
        assert "cpu" in data["history"]
        assert "memory" in data["history"]
        assert len(data["history"]["cpu"]) >= 1
        assert len(data["history"]["memory"]) >= 1
