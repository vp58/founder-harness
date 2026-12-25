"""The list of computers has one writer at a time: a command and a sync never write over each other."""
import threading
import unittest
from unittest import mock

from founder_harness import network as net
from tests.test_network import NetworkCase


class OneWriter(NetworkCase):
    def test_a_change_waits_for_the_sync_that_is_running(self):
        a = self.first()
        inside, go = threading.Event(), threading.Event()

        def sync():      # stands for a sync that has read the list and has not written it yet
            with net._alone_here(a.root) as free:
                self.assertTrue(free)
                was = net.roster(a.root)
                inside.set()
                go.wait(20)
                was["computers"]["studio"]["os"] = "seen by the sync"
                net._save_roster(a.root, was)
        with a.on():
            other = threading.Thread(target=sync)
            other.start()
            inside.wait(20)
            threading.Timer(1, go.set).start()
            net.change(a.root, "studio", ["desk"], None)
            other.join()
            now = net.roster(a.root)["computers"]["studio"]
        self.assertEqual((now["labels"], now["os"]), (["desk"], "seen by the sync"))

    def test_a_change_that_cannot_wait_longer_says_so_and_changes_nothing(self):
        a = self.first()
        with a.on(), mock.patch.object(net, "LIST_WAIT", 0):
            was, said, held, done = net.roster(a.root), [], threading.Event(), threading.Event()

            def busy():
                with net._alone_here(a.root):
                    held.set()
                    done.wait(20)
            other = threading.Thread(target=busy)
            other.start()
            held.wait(20)
            for step in (lambda: net.change(a.root, "studio", ["desk"], None), lambda: net.remove(a.root, "studio"), lambda: net.assign(a.root, "brief", None, False, "Europe/Berlin")):
                with self.assertRaisesRegex(ValueError, "nothing was changed"):
                    step()
            done.set()
            other.join()
            self.assertEqual(net.roster(a.root), was)


if __name__ == "__main__":
    unittest.main()
