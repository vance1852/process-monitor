import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch, MagicMock
import psutil
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import app


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.anyio
async def test_process_list_returns_success():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/processes")
        assert response.status_code == 200
        data = response.json()
        assert "processes" in data
        assert isinstance(data["processes"], list)
        assert len(data["processes"]) > 0


@pytest.mark.anyio
async def test_process_list_sort_by_cpu():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/processes?sort_by=cpu")
        assert response.status_code == 200
        data = response.json()
        processes = data["processes"]
        
        cpu_values = [p["cpu_percent"] for p in processes]
        assert cpu_values == sorted(cpu_values, reverse=True)


@pytest.mark.anyio
async def test_process_list_sort_by_memory():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/processes?sort_by=memory")
        assert response.status_code == 200
        data = response.json()
        processes = data["processes"]
        
        memory_values = [p["memory_percent"] for p in processes]
        assert memory_values == sorted(memory_values, reverse=True)


@pytest.mark.anyio
async def test_process_search_filter():
    with patch("psutil.process_iter") as mock_process_iter:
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
        
        mock_process_iter.return_value = [mock_proc1, mock_proc2]
        
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/processes?search=chrome")
            assert response.status_code == 200
            data = response.json()
            processes = data["processes"]
            
            assert len(processes) == 1
            assert processes[0]["name"].lower() == "chrome.exe"


@pytest.mark.anyio
async def test_process_search_case_insensitive():
    with patch("psutil.process_iter") as mock_process_iter:
        mock_proc1 = MagicMock()
        mock_proc1.info = {
            'pid': 1001,
            'name': 'Chrome.exe',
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
        
        mock_process_iter.return_value = [mock_proc1, mock_proc2]
        
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/processes?search=CHROME")
            assert response.status_code == 200
            data = response.json()
            processes = data["processes"]
            
            assert len(processes) == 1


@pytest.mark.anyio
async def test_process_detail_returns_threads_and_connections():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/processes/1001")
        assert response.status_code == 200
        data = response.json()
        
        assert "num_threads" in data
        assert isinstance(data["num_threads"], int)
        assert data["num_threads"] > 0
        
        assert "connections" in data
        assert isinstance(data["connections"], list)
        
        assert "open_files" in data
        assert isinstance(data["open_files"], list)
        
        assert "memory_info" in data
        assert isinstance(data["memory_info"], dict)
        assert "rss" in data["memory_info"]
        assert "vms" in data["memory_info"]


@pytest.mark.anyio
async def test_process_not_found_returns_404():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/processes/9999")
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data
        assert "not found" in data["detail"].lower()


@pytest.mark.anyio
async def test_kill_process_success_returns_200():
    with patch("psutil.Process") as mock_process:
        mock_proc = MagicMock()
        mock_proc.terminate.return_value = None
        mock_process.return_value = mock_proc
        
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/processes/1001/kill")
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert "terminated" in data["message"]


@pytest.mark.anyio
async def test_kill_nonexistent_process_returns_error():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/processes/9999/kill")
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data


@pytest.mark.anyio
async def test_websocket_connection_and_data_receive():
    from fastapi.testclient import TestClient
    
    with patch("main.asyncio.sleep") as mock_sleep:
        mock_sleep.side_effect = Exception("Stop loop")
        
        client = TestClient(app)
        try:
            with client.websocket_connect("/ws") as websocket:
                data = websocket.receive_json()
                
                assert "system" in data
                assert "cpu_percent" in data["system"]
                assert "memory_percent" in data["system"]
                
                assert "history" in data
                assert "cpu" in data["history"]
                assert "memory" in data["history"]
                
                assert "processes" in data
                assert isinstance(data["processes"], list)
                
                assert "timestamp" in data["system"]
        except Exception as e:
            if "Stop loop" not in str(e):
                raise


@pytest.mark.anyio
async def test_index_page_returns_html():
    with patch("main.FileResponse") as mock_file_response:
        mock_file_response.return_value = "index.html content"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/")
            assert response.status_code == 200


@pytest.mark.anyio
async def test_process_list_contains_expected_fields():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/processes")
        assert response.status_code == 200
        data = response.json()
        processes = data["processes"]
        
        for proc in processes:
            assert "pid" in proc
            assert "name" in proc
            assert "cpu_percent" in proc
            assert "memory_percent" in proc
            assert "create_time" in proc
            assert "status" in proc


@pytest.mark.anyio
async def test_process_search_no_results():
    with patch("psutil.process_iter") as mock_process_iter:
        mock_proc1 = MagicMock()
        mock_proc1.info = {
            'pid': 1001,
            'name': 'chrome.exe',
            'cpu_percent': 45.5,
            'memory_percent': 12.3,
            'create_time': 1600000000.0,
            'status': 'running'
        }
        
        mock_process_iter.return_value = [mock_proc1]
        
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/processes?search=nonexistent")
            assert response.status_code == 200
            data = response.json()
            assert len(data["processes"]) == 0
