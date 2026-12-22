# Sourced by check-on-mac.sh and check-update-on-mac.sh.
# limit SECONDS COMMAND...: stop the command, and whatever it started, if it takes longer, and say
# so (macOS has no "timeout"). Nothing here may wait for a click nobody will make: a step that
# hangs must fail by name within minutes, not run into the job's time limit.
limit() {
  perl -e '
    my $seconds = shift;
    my $pid = fork;
    if (!$pid) { setpgrp(0, 0); exec @ARGV or exit 127; }
    $SIG{ALRM} = sub {
      kill "KILL", -$pid;
      print STDERR "STOPPED after $seconds seconds without finishing: @ARGV
";
      exit 124;
    };
    alarm $seconds;
    waitpid $pid, 0;
    exit($? & 127 ? 128 + ($? & 127) : $? >> 8);
  ' "$@"
}
