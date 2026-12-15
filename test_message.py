import subprocess

number = "+15555550100"  # replace with your own iMessage number

applescript = f'''
tell application "Messages"
    set targetService to 1st service whose service type = iMessage
    set targetBuddy to buddy "{number}" of targetService
    send "Test from Etsy monitor" to targetBuddy
end tell
'''

subprocess.run([
    "osascript",
    "-e",
    applescript
])