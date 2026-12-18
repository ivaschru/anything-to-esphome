"""Check actual Linux channel progress independently of the session identifier."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PORT = Path(__file__).resolve().parents[1] / "ports/monitor1"


@unittest.skipUnless(sys.platform == "linux", "The production credential channel requires Linux")
class GuardianProgressTests(unittest.TestCase):
    def test_only_new_successful_pulses_advance_the_sample(self):
        # A local socketpair exercises the real HELLO and message sequence.
        # No device, process takeover or clock setting is involved.
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp) / "pulses"
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-I", str(PORT), "-x", "c++", "-", "-o", str(binary)],
                           input=PROGRAM, text=True, check=True)
            subprocess.run([binary], check=True, timeout=15)


PROGRAM = r"""
#include "supervisor_client.h"
#include <cassert>
#include <sys/wait.h>

using namespace cgs1_supervisor;

int main() {
  int pair[2];
  assert(socketpair(AF_UNIX, SOCK_SEQPACKET, 0, pair) == 0);
  assert(configure_channel(pair[0]));
  const auto child = fork();
  assert(child >= 0);
  if (!child) {
    close(pair[0]);
    ChannelClient client;
    assert(client.open(pair[1], getppid(), getuid()));
    assert(client.hello() && client.generation() == 7);
    assert(client.last_pulse_sequence() == 0);
    assert(client.notify(Kind::PULSE));
    const auto first = client.last_pulse_sequence();
    assert(first == 1 && client.last_pulse_sequence() == first);
    assert(client.notify(Kind::OTA_PROGRESS, 1));
    assert(client.last_pulse_sequence() == first);
    assert(client.notify(Kind::PULSE));
    assert(client.last_pulse_sequence() == 3 && client.generation() == 7);
    assert(!client.notify(Kind::PULSE, 1));
    assert(client.last_pulse_sequence() == 3);
    _exit(0);
  }
  close(pair[1]);
  for (auto kind : {Kind::HELLO, Kind::PULSE, Kind::OTA_PROGRESS, Kind::PULSE}) {
    pollfd input{pair[0], POLLIN, 0};
    assert(poll(&input, 1, 5000) == 1);
    Frame message;
    assert(receive_frame(pair[0], child, getuid(), message) == Receive::FRAME);
    assert(message.kind == kind);
    if (kind == Kind::HELLO)
      assert(send_frame(pair[0], {Kind::ACK, 7, 0, clock_ms(), uint64_t(kind)}) == Send::SENT);
  }
  int result = 0;
  assert(waitpid(child, &result, 0) == child && WIFEXITED(result) && WEXITSTATUS(result) == 0);
  close(pair[0]);
}
"""
