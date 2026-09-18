using System;
using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;  
using System.Text;
using System.Threading;
using UnityEngine;

namespace MedicalSimulator.Tracking  
{
    public class UDPReceiver : MonoBehaviour
    {
        [Header("UDP Configuration")]
        [SerializeField] private int listenPort = 5005;

        private UdpClient udpClient;
        private Thread receiveThread;
        private bool isReceiving = false;

        private readonly ConcurrentQueue<PosePacketData> packetQueue = new ConcurrentQueue<PosePacketData>();

        public int QueueCount => packetQueue.Count;

        private void Start()
        {
            StartReceiver();
        }

        public void StartReceiver()
        {
            if (isReceiving) return;

            isReceiving = true;
            receiveThread = new Thread(ReceiveDataLoop)
            {
                IsBackground = true
            };
            receiveThread.Start();
            Debug.Log($"[UDPReceiver] Started listening on UDP port {listenPort}");
        }

        private void ReceiveDataLoop()
        {
            while (isReceiving)
            {
                try
                {
                    if (udpClient == null)
                    {
                        var socket = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp);
                        socket.SetSocketOption(SocketOptionLevel.Socket, SocketOptionName.ReuseAddress, true);
                        socket.ExclusiveAddressUse = false;
                        socket.ReceiveBufferSize = 65536;
                        socket.Bind(new IPEndPoint(IPAddress.Any, listenPort));
                        udpClient = new UdpClient { Client = socket };
                        Debug.Log($"[UDPReceiver] Bound UDP port {listenPort} successfully (Zero-Lag ReuseAddress enabled).");
                    }

                    IPEndPoint remoteEndPoint = new IPEndPoint(IPAddress.Any, listenPort);

                    while (isReceiving && udpClient != null)
                    {
                        byte[] data = udpClient.Receive(ref remoteEndPoint);

                        // Zero-lag: drain socket buffer and keep only the newest packet
                        while (udpClient != null && udpClient.Available > 0)
                        {
                            data = udpClient.Receive(ref remoteEndPoint);
                        }

                        if (data != null && data.Length > 0)
                        {
                            string jsonString = Encoding.UTF8.GetString(data);
                            PosePacketData packet = JsonUtility.FromJson<PosePacketData>(jsonString);
                            if (packet != null)
                            {
                                packetQueue.Enqueue(packet);
                            }
                        }
                    }
                }
                catch (SocketException ex)
                {
                    if (isReceiving)
                    {
                        Debug.LogWarning($"[UDPReceiver] Socket notice on port {listenPort}: {ex.Message}. Retrying in 1s...");
                        try { udpClient?.Close(); } catch { }
                        udpClient = null;
                        Thread.Sleep(1000);
                    }
                }
                catch (Exception ex)
                {
                    if (isReceiving)
                    {
                        Debug.LogWarning($"[UDPReceiver] Receive loop exception: {ex.Message}. Retrying in 1s...");
                        try { udpClient?.Close(); } catch { }
                        udpClient = null;
                        Thread.Sleep(1000);
                    }
                }
            }
        }

        public bool TryGetLatestPacket(out PosePacketData latestPacket)
        {
            latestPacket = null;
            bool found = false;
            while (packetQueue.TryDequeue(out PosePacketData packet))
            {
                latestPacket = packet;
                found = true;
            }
            return found;
        }

        private void OnDestroy()
        {
            StopReceiver();
        }

        private void OnApplicationQuit()
        {
            StopReceiver();
        }

        public void StopReceiver()
        {
            isReceiving = false;
            if (udpClient != null)
            {
                try { udpClient.Close(); } catch { }
                udpClient = null;
            }
            if (receiveThread != null && receiveThread.IsAlive)
            {
                try { receiveThread.Abort(); } catch { }
                receiveThread = null;
            }
            Debug.Log("[UDPReceiver] Stopped UDP listener.");
        }
    }
}
