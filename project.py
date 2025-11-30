#!/usr/bin/env python3
import socket
import sys
import struct

DEFAULT_PORT = 69
BLOCK_SIZE = 512
TIMEOUT = 5     # 서버 응답 대기 시간 (초)
RETRY = 5       # 응답 없을 시 재전송 시도 횟수

# TFTP Opcode 정의
OP_RRQ = 1
OP_WRQ = 2
OP_DATA = 3
OP_ACK = 4
OP_ERROR = 5


# RRQ / WRQ 패킷 생성 함수
# 형식: [Opcode:2바이트][파일명]\0[모드:octet]\0
def make_request_packet(opcode, filename, mode="octet"):
    return struct.pack("!H", opcode) + filename.encode() + b'\0' + mode.encode() + b'\0'


# ACK 패킷 생성 함수
# 형식: [Opcode:2][Block#:2]
def make_ack_packet(block):
    return struct.pack("!HH", OP_ACK, block)


# ------------------------ GET 요청 (파일 다운로드) ------------------------
def send_rrq(sock, server, filename):
    packet = make_request_packet(OP_RRQ, filename)
    sock.sendto(packet, server)


def tftp_get(server, filename):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)  # UDP 소켓 생성
    sock.settimeout(TIMEOUT)

    send_rrq(sock, server, filename)

    retries = 0
    block_expected = 1  # 첫 블록 번호는 1

    f = open(filename, "wb")  # 서버에서 받은 데이터 저장 파일

    while True:
        try:
            data, addr = sock.recvfrom(516)  # DATA 패킷 최대 크기 = 2 + 2 + 512 = 516
        except socket.timeout:
            retries += 1
            if retries > RETRY:
                print("서버 응답 없음 (다운로드 실패)")
                f.close()
                return
            # 타임아웃 시 RRQ 다시 전송
            send_rrq(sock, server, filename)
            continue

        opcode = struct.unpack("!H", data[:2])[0]  # 첫 2바이트에서 opcode 추출

        # ERROR opcode 처리
        if opcode == OP_ERROR:
            print("서버 오류:", data[4:].decode(errors='ignore'))
            f.close()
            return

        # DATA opcode 처리
        if opcode == OP_DATA:
            block = struct.unpack("!H", data[2:4])[0]  # 블록 번호 추출
            # 예상한 번호의 블록이면 파일에 저장
            if block == block_expected:
                f.write(data[4:])
                sock.sendto(make_ack_packet(block), addr)  # ACK 응답
                block_expected += 1

                # 마지막 패킷: 512바이트 미만이면 종료
                if len(data) < 516:
                    print("✔ 다운로드 완료:", filename)
                    f.close()
                    return


# ------------------------ PUT 요청 (파일 업로드) ------------------------
def send_wrq(sock, server, filename):
    packet = make_request_packet(OP_WRQ, filename)
    sock.sendto(packet, server)


def tftp_put(server, filename):
    # 업로드할 파일 존재 확인
    try:
        f = open(filename, "rb")
    except FileNotFoundError:
        print("로컬 파일 없음:", filename)
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(TIMEOUT)

    send_wrq(sock, server, filename)

    retries = 0
    block_sent = 0  # 최초 ACK를 기다린 후 DATA 1번 블록 보내기 시작

    while True:
        try:
            data, addr = sock.recvfrom(516)
        except socket.timeout:
            retries += 1
            if retries > RETRY:
                print("서버 응답 없음 (업로드 실패)")
                f.close()
                return
            # WRQ 재전송
            send_wrq(sock, server, filename)
            continue

        opcode = struct.unpack("!H", data[:2])[0]

        # ERROR opcode 처리
        if opcode == OP_ERROR:
            print("서버 오류:", data[4:].decode(errors='ignore'))
            f.close()
            return

        # ACK opcode 처리
        if opcode == OP_ACK:
            ack_block = struct.unpack("!H", data[2:4])[0]
            # ACK가 정상인 경우 다음 데이터 블록 전송
            if ack_block == block_sent:
                block_sent += 1
                chunk = f.read(BLOCK_SIZE)  # 최대 512바이트 읽어서 DATA 패킷 생성
                packet = struct.pack("!HH", OP_DATA, block_sent) + chunk
                sock.sendto(packet, addr)

                # 마지막 블록이면 종료
                if len(chunk) < BLOCK_SIZE:
                    print("업로드 완료:", filename)
                    f.close()
                    return


# ------------------------ 명령어 파싱 및 진입점 ------------------------
def main():
    if len(sys.argv) < 4:
        print("사용법: mytftp host [-p port] [get|put] filename")
        return

    host = sys.argv[1]   # IP 또는 도메인
    port = DEFAULT_PORT

    idx = 2
    # 포트 지정 옵션 처리
    if sys.argv[2] == "-p":
        port = int(sys.argv[3])
        idx = 4

    mode = sys.argv[idx]       # get 또는 put
    filename = sys.argv[idx + 1]

    server = (host, port)

    # 모드별 함수 실행
    if mode == "get":
        tftp_get(server, filename)
    elif mode == "put":
        tftp_put(server, filename)
    else:
        print("지원하지 않는 모드:", mode)


if __name__ == "__main__":
    main()
