# CI flakiness: clang not found

State: closed. Comments shown: 1 of 1.

## Body

Sometimes, the mac os build fails due to an error about clang not being found, e.g. https://github.com/astral-sh/uv/actions/runs/11580779758/job/32240068407

>   = note: sh: line 1:  3503 Bus error: 10           /Applications/Xcode_15.4.app/Contents/Developer/usr/bin/xcodebuild -sdk /Applications/Xcode_15.4.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk -find clang 2> /dev/null
          cc: error: sh -c '/Applications/Xcode_15.4.app/Contents/Developer/usr/bin/xcodebuild -sdk /Applications/Xcode_15.4.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk -find clang 2> /dev/null' failed with exit code 35328: (null) (errno=No such file or directory)
          xcode-select: Failed to locate 'clang', requesting installation of command line developer tools.

## Comment 1 (member)

I haven't seen this anymore
