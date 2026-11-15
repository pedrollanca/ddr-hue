using System;
using System.Collections.Concurrent;
using System.Diagnostics;

public sealed class MameGame
{
    public readonly Process Process;
    public readonly ConcurrentQueue<string> Output = new ConcurrentQueue<string>();
    public string Error = "";
    public MameGame(string executable, string game, string lua, bool overlay)
    {
        var start = new ProcessStartInfo(executable);
        start.WorkingDirectory = System.IO.Path.GetDirectoryName(executable);
        start.UseShellExecute = false;
        start.RedirectStandardOutput = true;
        start.RedirectStandardError = true;
        start.Arguments = game + " -output network -autoboot_script \"" + lua + "\"" +
            (overlay ? " -view \"DDR System 573 Cabinet Lighting\"" : "");
        Process = new Process();
        Process.StartInfo = start;
        Process.OutputDataReceived += (s,e) => {
            if (e.Data != null && e.Data.StartsWith("DDR-OUTPUTS", StringComparison.Ordinal)) Output.Enqueue(e.Data);
            string old;
            while (Output.Count > 300) Output.TryDequeue(out old);
        };
        Process.ErrorDataReceived += (s,e) => { if (!String.IsNullOrWhiteSpace(e.Data)) Error = e.Data; };
        Process.Start();
        Process.BeginOutputReadLine();
        Process.BeginErrorReadLine();
    }
}
