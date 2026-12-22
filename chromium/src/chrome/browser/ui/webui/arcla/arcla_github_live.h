// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#ifndef CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_GITHUB_LIVE_H_
#define CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_GITHUB_LIVE_H_

#include <set>
#include <string>
#include <vector>

#include "base/functional/callback.h"
#include "base/memory/raw_ptr.h"
#include "base/memory/weak_ptr.h"
#include "base/time/time.h"
#include "base/timer/timer.h"
#include "mojo/public/cpp/bindings/receiver.h"
#include "mojo/public/cpp/bindings/remote.h"
#include "mojo/public/cpp/system/data_pipe.h"
#include "mojo/public/cpp/system/simple_watcher.h"
#include "services/network/public/mojom/websocket.mojom.h"
#include "url/gurl.h"
#include "url/origin.h"

namespace content {
class StoragePartition;
}

// Live GitHub folders (chromium/README.md, "GitHub folders"): one connection
// to GitHub's own live-update socket (alive.github.com, the one github.com's
// pages use to update themselves), made as the site with the login of one
// set of logins. It is told the socket's address and the signed channels to
// hear (a pull request's, an issue's state, the user's notifications), which
// GitHub gives its pages; it says which channel had news. It reads nothing
// else of a message. The protocol is GitHub's published @github/alive-client:
// {"subscribe": {<signed channel>: ""}} out, {"e": "msg", "ch": <channel>}
// in. A dropped connection is made again, after 2 s and then longer.
class ArclaGithubLive : public network::mojom::WebSocketHandshakeClient,
                        public network::mojom::WebSocketClient {
 public:
  using PushedCallback =
      base::RepeatingCallback<void(const std::string& channel)>;
  // `open` true when the socket opened, false when it dropped.
  using StateCallback = base::RepeatingCallback<void(bool open)>;

  ArclaGithubLive(content::StoragePartition* partition,
                  const url::Origin& site,
                  PushedCallback pushed,
                  StateCallback state);
  ArclaGithubLive(const ArclaGithubLive&) = delete;
  ArclaGithubLive& operator=(const ArclaGithubLive&) = delete;
  ~ArclaGithubLive() override;

  // The socket's address (the newest a page gave) and every channel to hear.
  // Connects when there is something to hear; subscribes to what is new and
  // leaves what is no longer asked for.
  void Set(const GURL& url, std::set<std::string> channels);

  bool open() const { return state_ == State::kOpen; }

 private:
  enum class State { kIdle, kConnecting, kOpen };

  void Connect();
  void Drop();
  void Retry();
  void SendSubscribe(const std::vector<std::string>& channels);
  void SendUnsubscribe(const std::vector<std::string>& channels);
  void SendText(std::string text);
  void Write();
  void OnWritable(MojoResult result, const mojo::HandleSignalsState& state);
  void OnReadable(MojoResult result, const mojo::HandleSignalsState& state);
  void ReadFrame();
  void OnMessage(const std::string& text);
  void OnPipeClosed();

  // network::mojom::WebSocketHandshakeClient:
  void OnOpeningHandshakeStarted(
      network::mojom::WebSocketHandshakeRequestPtr request) override;
  void OnFailure(const std::string& message,
                 int net_error,
                 int response_code) override;
  void OnConnectionEstablished(
      mojo::PendingRemote<network::mojom::WebSocket> socket,
      mojo::PendingReceiver<network::mojom::WebSocketClient> client_receiver,
      network::mojom::WebSocketHandshakeResponsePtr response,
      mojo::ScopedDataPipeConsumerHandle readable,
      mojo::ScopedDataPipeProducerHandle writable) override;

  // network::mojom::WebSocketClient:
  void OnDataFrame(bool finish,
                   network::mojom::WebSocketMessageType type,
                   uint64_t data_len) override;
  void OnDropChannel(bool was_clean,
                     uint16_t code,
                     const std::string& reason) override;
  void OnClosingHandshake() override;

  raw_ptr<content::StoragePartition> partition_;
  const url::Origin site_;
  PushedCallback pushed_;
  StateCallback state_changed_;

  GURL url_;
  std::set<std::string> channels_;
  // What the open socket has been asked to send.
  std::set<std::string> subscribed_;

  State state_ = State::kIdle;
  int failures_ = 0;
  base::OneShotTimer retry_timer_;
  base::OneShotTimer stable_timer_;

  mojo::Receiver<network::mojom::WebSocketHandshakeClient> handshake_{this};
  mojo::Receiver<network::mojom::WebSocketClient> client_{this};
  mojo::Remote<network::mojom::WebSocket> socket_;
  mojo::ScopedDataPipeConsumerHandle readable_;
  mojo::ScopedDataPipeProducerHandle writable_;
  mojo::SimpleWatcher readable_watcher_;
  mojo::SimpleWatcher writable_watcher_;

  // Messages to send, the first one partly written.
  std::vector<std::string> outbox_;
  size_t written_ = 0;
  bool announced_ = false;

  // The message being read: its bytes so far, how many the frame has, and
  // whether it is the message's last frame.
  std::string reading_;
  size_t frame_left_ = 0;
  bool frame_last_ = false;
  bool too_long_ = false;
  bool paused_ = false;

  base::WeakPtrFactory<ArclaGithubLive> weak_factory_{this};
};

#endif  // CHROME_BROWSER_UI_WEBUI_ARCLA_ARCLA_GITHUB_LIVE_H_
