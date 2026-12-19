//go:build windows

package main

import (
	"fmt"
	"os"
	"syscall"
	"unsafe"

	"golang.org/x/sys/windows"
)

const (
	detachedProcess                = 0x00000008
	processQueryLimitedInformation = 0x1000
	stillActive                    = 259
)

// detachAttributes starts the holder without a console in a new process
// group, so it survives the caller's console closing.
func detachAttributes() *syscall.SysProcAttr {
	return &syscall.SysProcAttr{CreationFlags: detachedProcess | syscall.CREATE_NEW_PROCESS_GROUP, HideWindow: true}
}

// detachAttributesList returns process-creation attributes to try in order
// when launching a background holder. Breaking away from a parent Job Object
// keeps the holder alive when an agent runner or shell closes its job on exit,
// also allowing standard detachment for jobs configured for silent breakaway.
func detachAttributesList() []*syscall.SysProcAttr {
	return []*syscall.SysProcAttr{
		{CreationFlags: detachedProcess | syscall.CREATE_NEW_PROCESS_GROUP | windows.CREATE_BREAKAWAY_FROM_JOB, HideWindow: true},
		detachAttributes(),
	}
}

var isProcessInJob = windows.NewLazySystemDLL("kernel32.dll").NewProc("IsProcessInJob")

func checkHolderIsolation() error {
	var inJob int32
	ok, _, err := isProcessInJob.Call(uintptr(windows.CurrentProcess()), 0, uintptr(unsafe.Pointer(&inJob)))
	if ok == 0 {
		return fmt.Errorf("check the background sender's Windows job membership: %w", err)
	}
	if inJob != 0 {
		// Breakaway can leave the holder in an outer job. Check the job the
		// holder landed in so an outer job without kill-on-close is allowed.
		var limits windows.JOBOBJECT_EXTENDED_LIMIT_INFORMATION
		if err := windows.QueryInformationJobObject(0, windows.JobObjectExtendedLimitInformation, uintptr(unsafe.Pointer(&limits)), uint32(unsafe.Sizeof(limits)), nil); err != nil {
			return fmt.Errorf("check the background sender's Windows job limits: %w", err)
		}
		if limits.BasicLimitInformation.LimitFlags&windows.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE != 0 {
			return NewFailure(failureLocal, "the background sender is still in a Windows job that can stop it when the launcher exits; use cdx send --wait", retryNever)
		}
	}
	return nil
}

func processAlive(pid int) bool {
	if pid <= 0 {
		return false
	}
	handle, err := syscall.OpenProcess(processQueryLimitedInformation, false, uint32(pid))
	if err != nil {
		return false
	}
	defer syscall.CloseHandle(handle)
	var code uint32
	if err := syscall.GetExitCodeProcess(handle, &code); err != nil {
		return false
	}
	return code == stillActive
}

// terminateProcess stops a background holder by killing its process.
func terminateProcess(pid int) error {
	process, err := os.FindProcess(pid)
	if err != nil {
		return err
	}
	return process.Kill()
}
