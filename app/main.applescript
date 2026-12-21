-- OP-Z Backup: records the pattern selected on the OP-Z into an Ableton Live set.
on run
	set appIcon to path to resource "applet.icns"
	try
		set choice to button returned of (display dialog "Back up the pattern selected on the OP-Z into Ableton Live." & return & return & "How long is the pattern?" buttons {"4 bars", "8 bars", "16 bars"} default button "8 bars" with title "OP-Z Backup" with icon appIcon)
	on error number -128
		return
	end try
	set bars to word 1 of choice

	set logFile to do shell script "mktemp -t opzbackup"
	set q to quoted form of logFile
	do shell script "( PYTHONUNBUFFERED=1 \"__OPZ_DIR__/opz-backup\" --bars " & bars & "; echo \"EXIT $?\" ) > " & q & " 2>&1 &"

	set progress total steps to 9
	set progress completed steps to 0
	set progress description to "Backing up " & bars & " bars from the OP-Z"
	set progress additional description to "Starting…"

	try
		repeat
			delay 0.4
			set step to do shell script "grep -o '\\[[0-9]*/[0-9]*\\] .*' " & q & " | tail -1; true"
			if step is not "" then
				set n to (do shell script "echo " & quoted form of step & " | sed -E 's/^\\[([0-9]+)\\/.*/\\1/'") as integer
				set label to do shell script "echo " & quoted form of step & " | sed -E 's/^[^ ]+ //'"
				set progress completed steps to n - 1
				set progress additional description to "Recording " & label & " (" & n & " of 9). Leave the OP-Z alone."
			end if
			set exitLine to do shell script "grep '^EXIT' " & q & "; true"
			if exitLine is not "" then exit repeat
		end repeat
	on error number -128
		-- Stop was pressed: end the recording, which also stops and unmutes the OP-Z
		do shell script "pkill -TERM -f opz_backup.py; true"
		return
	end try

	if exitLine is "EXIT 0" then
		set progress completed steps to 9
		set setName to do shell script "grep '\\.als$' " & q & " | tail -1 | sed -E 's/.*\\/(.*)\\.als$/\\1/'"
		set summary to do shell script "grep -E '^  (tempo|stems|midi|empty)' " & q & " | sed 's/^  //'; true"
		set warnText to do shell script "grep -A2 WARNING " & q & " | sed 's/^ *//'; true"
		display notification summary with title "OP-Z backed up" subtitle setName
		if warnText is not "" then display alert "Backed up, with a warning" message warnText as warning
	else
		set msg to do shell script "grep -v -E '^EXIT|^Recording|^  \\[|^$' " & q & " | tail -8; true"
		if msg is "" then set msg to "The backup stopped unexpectedly."
		display alert "OP-Z backup didn't finish" message msg as critical
	end if
	do shell script "rm -f " & q
end run
