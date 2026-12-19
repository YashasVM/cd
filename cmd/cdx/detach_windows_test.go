package main

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
)

func TestDetachedSendFromWindowsJob(t *testing.T) {
	binary := filepath.Join(t.TempDir(), "cdx.exe")
	if output, err := exec.Command("go", "build", "-o", binary, ".").CombinedOutput(); err != nil {
		t.Fatalf("build: %v: %s", err, output)
	}
	source := filepath.Join(t.TempDir(), "file with spaces.txt")
	writeTestFile(t, source, []byte("job test"))

	for _, tc := range []struct {
		name  string
		flags uint32
	}{
		{"breakaway allowed", windows.JOB_OBJECT_LIMIT_BREAKAWAY_OK},
		{"breakaway denied", 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			relay := newFakeRelay(t, "11111")
			dir := t.TempDir()
			t.Setenv("CD_STATE_DIR", dir)
			job, err := windows.CreateJobObject(nil, nil)
			if err != nil {
				t.Fatal(err)
			}
			defer func() {
				if job != 0 {
					_ = windows.CloseHandle(job)
				}
			}()
			var limits windows.JOBOBJECT_EXTENDED_LIMIT_INFORMATION
			limits.BasicLimitInformation.LimitFlags = windows.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | tc.flags
			if _, err := windows.SetInformationJobObject(job, windows.JobObjectExtendedLimitInformation, uintptr(unsafe.Pointer(&limits)), uint32(unsafe.Sizeof(limits))); err != nil {
				t.Fatal(err)
			}

			ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
			defer cancel()
			wrapper := exec.CommandContext(ctx, os.Args[0], "-test.run=^TestWindowsJobSendHelper$", "--", binary, source)
			wrapper.Env = append(os.Environ(), "CDX_TEST_WINDOWS_JOB_SEND=1")
			// Isolate the wrapper from any job that owns the test runner.
			wrapper.SysProcAttr = detachAttributesList()[0]
			input, err := wrapper.StdinPipe()
			if err != nil {
				t.Fatal(err)
			}
			var stdout, stderr bytes.Buffer
			wrapper.Stdout, wrapper.Stderr = &stdout, &stderr
			if err := wrapper.Start(); err != nil {
				t.Fatal(err)
			}
			defer func() {
				_ = wrapper.Process.Kill()
				_ = wrapper.Wait()
			}()
			process, err := windows.OpenProcess(windows.PROCESS_SET_QUOTA|windows.PROCESS_TERMINATE, false, uint32(wrapper.Process.Pid))
			if err != nil {
				t.Fatal(err)
			}
			err = windows.AssignProcessToJobObject(job, process)
			_ = windows.CloseHandle(process)
			if err != nil {
				t.Fatal(err)
			}
			// Release the wrapper only after it belongs to the job.
			_ = input.Close()
			err = wrapper.Wait()
			if closeErr := windows.CloseHandle(job); closeErr != nil {
				t.Fatal(closeErr)
			}
			job = 0
			if tc.flags == 0 {
				var failure failureOutput
				if err == nil || json.Unmarshal(stdout.Bytes(), &failure) != nil || !strings.Contains(failure.Error.Message, "Windows job") || !strings.Contains(stderr.String(), "--wait") {
					t.Fatalf("restricted send: %v, stdout %q, stderr %q", err, &stdout, &stderr)
				}
				select {
				case <-relay.join:
					t.Fatal("restricted holder joined the relay")
				default:
				}
				return
			}
			var ready readyOutput
			if err != nil || json.Unmarshal(stdout.Bytes(), &ready) != nil || ready.Code != "11111" {
				t.Fatalf("detached send: %v, stdout %q, stderr %q", err, &stdout, &stderr)
			}
			state, err := readState(dir, ready.Code)
			if err != nil {
				t.Fatal(err)
			}
			t.Cleanup(func() { _ = terminateProcess(state.PID) })
			if !processAlive(state.PID) {
				t.Fatal("holder stopped when the Windows job closed")
			}
		})
	}
}

func TestWindowsJobSendHelper(t *testing.T) {
	if os.Getenv("CDX_TEST_WINDOWS_JOB_SEND") != "1" {
		return
	}
	_, _ = io.Copy(io.Discard, os.Stdin)
	args := os.Args[len(os.Args)-2:]
	send := exec.Command(args[0], "send", "--json", args[1])
	send.Stdout, send.Stderr = os.Stdout, os.Stderr
	if send.Run() != nil {
		os.Exit(1)
	}
	os.Exit(0)
}
