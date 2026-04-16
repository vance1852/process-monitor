import pytest
import asyncio
import psutil
from unittest.mock import Mock, patch, MagicMock
from fastapi.testclient import TestClient
from fastapi import WebSocketDisconnect
from httpx import AsyncClient
import main


MOCK_PROCESSES_DATA = [
    {"pid": 1, "name": "system", "cpu_percent": 10.5, "memory_percent": 5.2, "create_time": 1000000, "status": "running"},
    {"pid": 2, "name": "python", "cpu_percent": 25.3, "memory_percent": 15.7, "create_time": 2000000, "status": "running"},
    {"pid": 3, "name": "chrome", "cpu_percent": 45.8, "memory_percent": 30.2, "create_time": 3000000, "status": "running"},
    {"pid": 4, "name": "node", "cpu_percent": 15.1, "memory_percent": 10.0, "create_time": 4000000, "status": "sleeping"},
]


class MockProcessIter:
    def __init__(self, data):
        self.data = data
    
    def __iter__(self):
        for item in self.data:
            proc = Mock()
            proc.info = item
            yield proc


class MockProcess:
    def __init__(self, data):
        self.data = data
        self.pid = data["pid"]
    
    def name(self):
        return self.data["name"]
    
    def cpu_percent(self, interval=None):
        return self.data["cpu_percent"]
    
    def memory_percent(self):
        return self.data["memory_percent"]
    
    def create_time(self):
        return self.data["create_time"]
    
    def status(self):
        return self.data["status"]
    
    def num_threads(self):
        return 5
    
    def open_files(self):
        class FileObj:
            def __init__(self, path):
                self.path = path
        return [FileObj("/file/1"), FileObj("/file/2")]
    
    def connections(self):
        class ConnObj:
            fd = 1
            family = "AF_INET"
            type = "SOCK_STREAM"
            status = "ESTABLISHED"
            class LAddr:
                ip = "127.0.0.1"
                port = 8080
            class RAddr:
                ip = "192.168.1.1"
                port = 443
            laddr = LAddr()
            raddr = RAddr()
        return [ConnObj()]
    
    def memory_info(self):
        class MemInfo:
            rss = 1024 * 1024 * 100
            vms = 1024 * 1024 * 200
        return MemInfo()
    
    def terminate(self):
        return True


@pytest.fixture
def mock_psutil():
    with patch('main.psutil') as mock_ps:
        mock_ps.process_iter.return_value = MockProcessIter(MOCK_PROCESSES_DATA)
        
        def mock_process(pid):
            for item in MOCK_PROCESSES_DATA:
                if item["pid"] == pid:
                    return MockProcess(item)
            raise psutil.NoSuchProcess(pid)
        
        mock_ps.Process = mock_process
        mock_ps.NoSuchProcess = psutil.NoSuchProcess
        mock_ps.AccessDenied = psutil.AccessDenied
        mock_ps.ZombieProcess = psutil.ZombieProcess
        
        mock_mem = Mock()
        mock_mem.percent = 50.0
        mock_ps.virtual_memory.return_value = mock_mem
        mock_ps.cpu_percent.return_value = 30.0
        
        mock_disk = Mock()
        mock_disk.read_bytes = 1000
        mock_disk.write_bytes = 2000
        mock_ps.disk_io_counters.return_value = mock_disk
        
        yield mock_ps


class TestProcessListAPI:
    @pytest.mark.asyncio
    async def test_process_list_returns_success(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes")
            assert response.status_code == 200
            data = response.json()
            assert "processes" in data
            assert len(data["processes"]) == 4
    
    @pytest.mark.asyncio
    async def test_sort_by_cpu(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes?sort_by=cpu")
            assert response.status_code == 200
            data = response.json()
            processes = data["processes"]
            cpu_values = [p["cpu_percent"] for p in processes]
            assert cpu_values == sorted(cpu_values, reverse=True)
    
    @pytest.mark.asyncio
    async def test_sort_by_memory(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes?sort_by=memory")
            assert response.status_code == 200
            data = response.json()
            processes = data["processes"]
            memory_values = [p["memory_percent"] for p in processes]
            assert memory_values == sorted(memory_values, reverse=True)
    
    @pytest.mark.asyncio
    async def test_search_by_name(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes?search=python")
            assert response.status_code == 200
            data = response.json()
            processes = data["processes"]
            assert len(processes) == 1
            assert processes[0]["name"].lower() == "python"
    
    @pytest.mark.asyncio
    async def test_search_case_insensitive(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes?search=PYTHON")
            assert response.status_code == 200
            data = response.json()
            processes = data["processes"]
            assert len(processes) == 1
            assert processes[0]["name"].lower() == "python"
    
    @pytest.mark.asyncio
    async def test_search_no_match(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes?search=nonexistent")
            assert response.status_code == 200
            data = response.json()
            assert len(data["processes"]) == 0


class TestProcessDetailAPI:
    @pytest.mark.asyncio
    async def test_process_detail_returns_all_fields(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes/1")
            assert response.status_code == 200
            data = response.json()
            assert "pid" in data
            assert "name" in data
            assert "cpu_percent" in data
            assert "memory_percent" in data
            assert "create_time" in data
            assert "status" in data
            assert "num_threads" in data
            assert "open_files" in data
            assert "connections" in data
            assert "memory_info" in data
    
    @pytest.mark.asyncio
    async def test_process_detail_has_threads(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes/1")
            assert response.status_code == 200
            data = response.json()
            assert data["num_threads"] == 5
    
    @pytest.mark.asyncio
    async def test_process_detail_has_connections(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes/1")
            assert response.status_code == 200
            data = response.json()
            assert len(data["connections"]) > 0
            assert "local_addr" in data["connections"][0]
            assert "remote_addr" in data["connections"][0]
    
    @pytest.mark.asyncio
    async def test_process_not_found_returns_404(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.get("/api/processes/99999")
            assert response.status_code == 404
            data = response.json()
            assert "Process not found" in data["detail"]


class TestKillAPI:
    @pytest.mark.asyncio
    async def test_kill_success_returns_200(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.post("/api/processes/1/kill")
            assert response.status_code == 200
            data = response.json()
            assert data["success"] == True
            assert "terminated" in data["message"]
    
    @pytest.mark.asyncio
    async def test_kill_nonexistent_process_returns_error(self, mock_psutil):
        async with AsyncClient(app=main.app, base_url="http://test") as client:
            response = await client.post("/api/processes/99999/kill")
            assert response.status_code == 404
            data = response.json()
            assert "Process not found" in data["detail"]


class TestWebSocket:
    def test_websocket_connect_and_receive_data(self, mock_psutil):
        client = TestClient(main.app)
        call_count = 0
        
        async def mock_sleep(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count >= 2:
                raise WebSocketDisconnect()
        
        with patch('main.asyncio.sleep', mock_sleep):
            try:
                with client.websocket_connect("/ws") as websocket:
                    data = websocket.receive_json()
                    assert "system" in data
                    assert "history" in data
                    assert "processes" in data
                    
                    assert "cpu_percent" in data["system"]
                    assert "memory_percent" in data["system"]
                    
                    assert "cpu" in data["history"]
                    assert "memory" in data["history"]
                    
                    assert len(data["processes"]) > 0
                    assert "pid" in data["processes"][0]
                    assert "name" in data["processes"][0]
            except WebSocketDisconnect:
                pass
    
    def test_websocket_process_data_structure(self, mock_psutil):
        client = TestClient(main.app)
        call_count = 0
        
        async def mock_sleep(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count >= 2:
                raise WebSocketDisconnect()
        
        with patch('main.asyncio.sleep', mock_sleep):
            try:
                with client.websocket_connect("/ws") as websocket:
                    data = websocket.receive_json()
                    process = data["processes"][0]
                    assert "cpu_percent" in process
                    assert "memory_percent" in process
                    assert "status" in process
            except WebSocketDisconnect:
                pass


class TestIndexEndpoint:
    @pytest.mark.asyncio
    async def test_index_returns_html(self):
        with patch('main.FileResponse') as mock_file:
            class MockFileResponse:
                media_type = "text/html"
                async def __call__(self, scope, receive, send):
                    await send({"type": "http.response.start", "status": 200, "headers": []})
                    await send({"type": "http.response.body", "body": b"<html></html>"})
            mock_file.return_value = MockFileResponse()
            async with AsyncClient(app=main.app, base_url="http://test") as client:
                response = await client.get("/")
                assert response.status_code == 200
