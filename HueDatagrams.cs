using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

public sealed class HueDatagrams : IDisposable
{
    private const string SslLibrary = "libssl-3-x64__.dll";
    private const string CryptoLibrary = "libcrypto-3-x64__.dll";
    private const CallingConvention C = CallingConvention.Cdecl;

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr LoadLibraryEx(string path, IntPtr file, uint flags);

    [UnmanagedFunctionPointer(C)]
    private delegate uint PskCallback(IntPtr ssl, IntPtr hint, IntPtr identity,
        uint identityCapacity, IntPtr key, uint keyCapacity);

    [DllImport(SslLibrary, CallingConvention = C)] private static extern IntPtr DTLS_client_method();
    [DllImport(SslLibrary, CallingConvention = C)] private static extern IntPtr SSL_CTX_new(IntPtr method);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern void SSL_CTX_free(IntPtr context);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern int SSL_CTX_set_cipher_list(IntPtr context, string ciphers);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern void SSL_CTX_set_psk_client_callback(IntPtr context, PskCallback callback);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern IntPtr SSL_new(IntPtr context);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern void SSL_free(IntPtr ssl);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern void SSL_set_bio(IntPtr ssl, IntPtr read, IntPtr write);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern int SSL_connect(IntPtr ssl);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern int SSL_get_error(IntPtr ssl, int result);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern int SSL_handle_events(IntPtr ssl);
    [DllImport(SslLibrary, CallingConvention = C)] private static extern int SSL_write(IntPtr ssl, byte[] message, int size);
    [DllImport(CryptoLibrary, CallingConvention = C)] private static extern IntPtr BIO_new_dgram(int socket, int closeFlag);
    [DllImport(CryptoLibrary, CallingConvention = C)] private static extern int BIO_ctrl(IntPtr bio, int command, int value, IntPtr data);
    [DllImport(CryptoLibrary, CallingConvention = C)] private static extern int BIO_free(IntPtr bio);
    [DllImport(CryptoLibrary, CallingConvention = C)] private static extern IntPtr BIO_ADDR_new();
    [DllImport(CryptoLibrary, CallingConvention = C)] private static extern void BIO_ADDR_free(IntPtr address);
    [DllImport(CryptoLibrary, CallingConvention = C)] private static extern int BIO_ADDR_rawmake(IntPtr address, int family, byte[] ip, UIntPtr size, ushort port);

    private Socket socket;
    private IntPtr context;
    private IntPtr ssl;
    private readonly PskCallback callback;

    public HueDatagrams(string libraryDirectory, string address, string identity, byte[] key)
    {
        foreach (string library in new[] { CryptoLibrary, SslLibrary })
            if (LoadLibraryEx(Path.Combine(libraryDirectory, library), IntPtr.Zero, 0x1100) == IntPtr.Zero)
                throw new IOException("Unable to load OpenSSL for Hue Entertainment.");

        byte[] identityBytes = Encoding.ASCII.GetBytes(identity + "\0");
        callback = (session, hint, identityBuffer, identityCapacity, keyBuffer, keyCapacity) =>
        {
            if (identityBytes.Length > identityCapacity || key.Length > keyCapacity) return 0;
            Marshal.Copy(identityBytes, 0, identityBuffer, identityBytes.Length);
            Marshal.Copy(key, 0, keyBuffer, key.Length);
            return (uint)key.Length;
        };

        try
        {
            var ip = IPAddress.Parse(address);
            var endpoint = new IPEndPoint(ip, 2100);
            socket = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp);
            socket.Connect(endpoint);
            socket.Blocking = false;

            context = SSL_CTX_new(DTLS_client_method());
            if (context == IntPtr.Zero || SSL_CTX_set_cipher_list(context, "PSK-AES128-GCM-SHA256") != 1)
                throw new IOException("Could not initialize Hue Entertainment encryption.");
            SSL_CTX_set_psk_client_callback(context, callback);
            ssl = SSL_new(context);
            if (ssl == IntPtr.Zero) throw new IOException("Could not create a Hue Entertainment session.");

            IntPtr bio = BIO_new_dgram(socket.Handle.ToInt32(), 0);
            if (bio == IntPtr.Zero) throw new IOException("Could not create a Hue datagram transport.");
            try
            {
                IntPtr peer = BIO_ADDR_new();
                if (peer == IntPtr.Zero) throw new IOException("Could not allocate the Hue Bridge address.");
                try
                {
                    ushort port = unchecked((ushort)IPAddress.HostToNetworkOrder((short)endpoint.Port));
                    if (BIO_ADDR_rawmake(peer, 2, ip.GetAddressBytes(), new UIntPtr(4), port) != 1 ||
                        BIO_ctrl(bio, 32, 0, peer) <= 0)
                        throw new IOException("Could not set the Hue datagram peer.");
                }
                finally { BIO_ADDR_free(peer); }

                SSL_set_bio(ssl, bio, bio);
                bio = IntPtr.Zero;
            }
            finally { if (bio != IntPtr.Zero) BIO_free(bio); }

            var timer = Stopwatch.StartNew();
            while (timer.ElapsedMilliseconds < 5000)
            {
                int result = SSL_connect(ssl);
                if (result == 1) return;
                int error = SSL_get_error(ssl, result);
                if (error != 2 && error != 3)
                    throw new IOException("Hue Entertainment handshake failed (" + error + ").");
                socket.Poll(20000, error == 2 ? SelectMode.SelectRead : SelectMode.SelectWrite);
                SSL_handle_events(ssl);
            }
            throw new IOException("Hue Entertainment handshake timed out.");
        }
        catch
        {
            Dispose();
            throw;
        }
    }

    public void Send(byte[] frame)
    {
        int result = SSL_write(ssl, frame, frame.Length);
        if (result != frame.Length)
            throw new IOException("Hue datagram write failed (" + SSL_get_error(ssl, result) + ").");
    }

    public void Dispose()
    {
        if (ssl != IntPtr.Zero) { SSL_free(ssl); ssl = IntPtr.Zero; }
        if (context != IntPtr.Zero) { SSL_CTX_free(context); context = IntPtr.Zero; }
        if (socket != null) { socket.Dispose(); socket = null; }
    }
}
