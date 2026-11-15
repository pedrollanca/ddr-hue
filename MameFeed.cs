using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Sockets;
using System.Text;
using System.Threading.Tasks;

public sealed class MameFeed : IDisposable
{
    public readonly Dictionary<string,int> Values = new Dictionary<string,int>(StringComparer.Ordinal);
    private TcpClient socket;
    private Task connection;
    private DateTime retry;
    private readonly List<byte> record = new List<byte>();
    private bool discard;
    public bool Connected { get; private set; }
    public string Status = "Waiting for TCP 8000";
    public void Line(string line)
    {
        if (line == "DDR-OUTPUTS" || line.StartsWith("DDR-OUTPUTS\t", StringComparison.Ordinal)) {
            foreach (string field in line.Split('\t')) {
                int equal = field.LastIndexOf('=');
                int value;
                if (equal <= 0 || equal % 2 != 0 || !int.TryParse(field.Substring(equal + 1), out value)) continue;
                byte[] bytes = new byte[equal / 2];
                for (int i = 0; i < bytes.Length; i++) bytes[i] = Convert.ToByte(field.Substring(i * 2, 2), 16);
                Values[Encoding.UTF8.GetString(bytes)] = value;
            }
            return;
        }
        int split = line.LastIndexOf('=');
        if (split <= 0) return;
        string name = line.Substring(0, split).Trim();
        string raw = line.Substring(split + 1).Trim();
        if (name.Equals("mame_stop", StringComparison.OrdinalIgnoreCase) ||
            name.Equals("mame_start", StringComparison.OrdinalIgnoreCase)) {
            Values.Clear();
            return;
        }
        int number;
        if (name.Length > 0 && int.TryParse(raw, out number)) Values[name] = number;
    }
    public void Poll(string host)
    {
        try {
            if (socket == null) {
                if (DateTime.UtcNow < retry) return;
                socket = new TcpClient();
                retry = DateTime.UtcNow.AddSeconds(2);
                connection = socket.ConnectAsync(host, 8000);
            }
            if (!connection.IsCompleted) {
                if (DateTime.UtcNow >= retry) throw new IOException("Connection timed out");
                return;
            }
            connection.GetAwaiter().GetResult();
            Connected = true;
            Status = "Connected to TCP 8000";
            var stream = socket.GetStream();
            byte[] bytes = new byte[8192];
            for (int attempt = 0; attempt < 16 && stream.DataAvailable; attempt++) {
                int count = stream.Read(bytes, 0, bytes.Length);
                for (int i = 0; i < count; i++) {
                    byte b = bytes[i];
                    if (b == 0 || b == 10 || b == 13) {
                        if (!discard && record.Count != 0) Line(Encoding.UTF8.GetString(record.ToArray()));
                        record.Clear();
                        discard = false;
                    } else if (!discard) {
                        if (record.Count == 65536) { record.Clear(); discard = true; }
                        else record.Add(b);
                    }
                }
            }
            if (socket.Client.Poll(0, SelectMode.SelectRead) && socket.Available == 0)
                throw new IOException("Connection closed");
        } catch (Exception) {
            Dispose();
            Status = "Waiting for MAME at " + host + ":8000";
            retry = DateTime.UtcNow.AddSeconds(1);
        }
    }
    public void Dispose()
    {
        if (socket != null) socket.Close();
        socket = null;
        connection = null;
        Connected = false;
        record.Clear();
        discard = false;
        Values.Clear();
    }
    public static byte[] Frame(string area, int sequence, int[] channels, int[][] rgb)
    {
        byte[] frame = new byte[52 + channels.Length * 7];
        Encoding.ASCII.GetBytes("HueStream").CopyTo(frame, 0);
        frame[9] = 2;
        frame[11] = (byte)sequence;
        Encoding.ASCII.GetBytes(Guid.Parse(area).ToString()).CopyTo(frame, 16);
        for (int i = 0; i < channels.Length; i++) {
            int offset = 52 + i * 7;
            frame[offset] = (byte)channels[i];
            for (int j = 0; j < 3; j++) {
                frame[offset + 1 + j * 2] = (byte)rgb[i][j];
                frame[offset + 2 + j * 2] = (byte)rgb[i][j];
            }
        }
        return frame;
    }
}
