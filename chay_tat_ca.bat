@echo off
rem Mo 4 cua so chay: consumer, canhbao, watchdog, producer (may host). Chay sau khi Docker da len.
cd /d D:\DATN
start "consumer" cmd /k myenv\Scripts\python.exe consumer.py
start "canhbao" cmd /k myenv\Scripts\python.exe canhbao.py
start "watchdog" cmd /k myenv\Scripts\python.exe watchdog.py
start "producer" cmd /k myenv\Scripts\python.exe producer.py
