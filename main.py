import asyncio
import psutil
import time
from datetime import datetime
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os

app = FastAPI(title="Process Monitor")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_DATA_POINTS = 300

cpu_history: List[float] = []
memory_history: List[float] = []
disk_read_history: List[float] = []
disk_write_history: List[float] = []
timestamps: List[str] = []

last_disk_io = psutil.disk_io_counters()
last_disk_time = time.time()


class ProcessInfo(BaseModel):
    pid: int
    name: str
    cpu_percent: float
    memory_percent: float
    create_time: float
    status: str


class ProcessDetail(BaseModel):
    pid: int
    name: str
    cpu_percent: float
    memory_percent: float
    create_time: float
    status: str
    num_threads: int
    open_files: List[str]
    connections: List[Dict[str, Any]]
    memory_info: Dict[str, Any]


class KillRequest(BaseModel):
    pid: int


def get_system_resources() -> Dict[str, Any]:
    global last_disk_io, last_disk_time
    
    cpu_percent = psutil.cpu_percent(interval=0.1)
    memory = psutil.virtual_memory()
    memory_percent = memory.percent
    
    current_disk_io = psutil.disk_io_counters()
    current_time = time.time()
    
    time_diff = current_time - last_disk_time
    if time_diff > 0:
        read_bytes_per_sec = (current_disk_io.read_bytes - last_disk_io.read_bytes) / time_diff
        write_bytes_per_sec = (current_disk_io.write_bytes - last_disk_io.write_bytes) / time_diff
    else:
        read_bytes_per_sec = 0
        write_bytes_per_sec = 0
    
    last_disk_io = current_disk_io
    last_disk_time = current_time
    
    return {
        "cpu_percent": cpu_percent,
        "memory_percent": memory_percent,
        "disk_read_bytes_per_sec": read_bytes_per_sec,
        "disk_write_bytes_per_sec": write_bytes_per_sec,
        "timestamp": datetime.now().strftime("%H:%M:%S")
    }


def update_history(data: Dict[str, Any]):
    global cpu_history, memory_history, disk_read_history, disk_write_history, timestamps
    
    cpu_history.append(data["cpu_percent"])
    memory_history.append(data["memory_percent"])
    disk_read_history.append(data["disk_read_bytes_per_sec"])
    disk_write_history.append(data["disk_write_bytes_per_sec"])
    timestamps.append(data["timestamp"])
    
    if len(cpu_history) > MAX_DATA_POINTS:
        cpu_history.pop(0)
        memory_history.pop(0)
        disk_read_history.pop(0)
        disk_write_history.pop(0)
        timestamps.pop(0)


def get_process_list(sort_by: str = "cpu", search: str = "") -> List[Dict[str, Any]]:
    processes = []
    
    for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent', 'create_time', 'status']):
        try:
            proc_info = proc.info
            if search and search.lower() not in proc_info['name'].lower():
                continue
            
            processes.append({
                "pid": proc_info['pid'],
                "name": proc_info['name'],
                "cpu_percent": proc_info['cpu_percent'] or 0,
                "memory_percent": proc_info['memory_percent'] or 0,
                "create_time": proc_info['create_time'],
                "status": proc_info['status']
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    
    if sort_by == "cpu":
        processes.sort(key=lambda x: x["cpu_percent"], reverse=True)
    elif sort_by == "memory":
        processes.sort(key=lambda x: x["memory_percent"], reverse=True)
    
    return processes


def get_process_detail(pid: int) -> Optional[Dict[str, Any]]:
    try:
        proc = psutil.Process(pid)
        
        open_files = []
        try:
            for f in proc.open_files():
                open_files.append(f.path)
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            pass
        
        connections = []
        try:
            for conn in proc.connections():
                connections.append({
                    "fd": conn.fd,
                    "family": str(conn.family),
                    "type": str(conn.type),
                    "local_addr": f"{conn.laddr.ip}:{conn.laddr.port}" if conn.laddr else None,
                    "remote_addr": f"{conn.raddr.ip}:{conn.raddr.port}" if conn.raddr else None,
                    "status": conn.status
                })
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            pass
        
        memory_info = {}
        try:
            mem = proc.memory_info()
            memory_info = {
                "rss": mem.rss,
                "vms": mem.vms,
                "rss_mb": round(mem.rss / (1024 * 1024), 2),
                "vms_mb": round(mem.vms / (1024 * 1024), 2)
            }
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            pass
        
        return {
            "pid": proc.pid,
            "name": proc.name(),
            "cpu_percent": proc.cpu_percent(interval=0.1),
            "memory_percent": proc.memory_percent(),
            "create_time": proc.create_time(),
            "status": proc.status(),
            "num_threads": proc.num_threads(),
            "open_files": open_files,
            "connections": connections,
            "memory_info": memory_info
        }
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return None


def kill_process(pid: int) -> bool:
    try:
        proc = psutil.Process(pid)
        proc.terminate()
        return True
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return False


@app.get("/")
async def read_index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))


@app.get("/api/processes")
async def list_processes(sort_by: str = "cpu", search: str = ""):
    return {"processes": get_process_list(sort_by, search)}


@app.get("/api/processes/{pid}")
async def get_process(pid: int):
    detail = get_process_detail(pid)
    if detail is None:
        raise HTTPException(status_code=404, detail="Process not found")
    return detail


@app.post("/api/processes/{pid}/kill")
async def kill_process_endpoint(pid: int):
    success = kill_process(pid)
    if not success:
        raise HTTPException(status_code=404, detail="Process not found or access denied")
    return {"success": True, "message": f"Process {pid} terminated"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            resources = get_system_resources()
            update_history(resources)
            
            processes = get_process_list(sort_by="cpu")
            
            data = {
                "system": {
                    "cpu_percent": resources["cpu_percent"],
                    "memory_percent": resources["memory_percent"],
                    "disk_read_bytes_per_sec": resources["disk_read_bytes_per_sec"],
                    "disk_write_bytes_per_sec": resources["disk_write_bytes_per_sec"],
                    "timestamp": resources["timestamp"]
                },
                "history": {
                    "cpu": cpu_history,
                    "memory": memory_history,
                    "disk_read": disk_read_history,
                    "disk_write": disk_write_history,
                    "timestamps": timestamps
                },
                "processes": processes[:50]
            }
            
            await websocket.send_json(data)
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"WebSocket error: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
