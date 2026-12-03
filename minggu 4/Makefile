.PHONY: proto test bench cost sim gateway up down logs

proto:
	protoc --python_out=. telemetry.proto || python3 -m grpc_tools.protoc -I. --python_out=. telemetry.proto
test:
	python3 -m unittest discover -s tests -v
bench:
	python3 benchmark_serialization.py
cost:
	python3 cost_calculator.py
sim:
	python3 simulated_sender.py
gateway:
	SERIAL_PORT=/tmp/ttyV0 python3 gateway_service.py --no-mqtt
up:
	docker compose up -d --build && docker compose ps
down:
	docker compose down
logs:
	docker compose logs -f gateway-bridge
