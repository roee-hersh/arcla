// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

#include "chrome/browser/ui/webui/arcla/arcla_github_live.h"

#include <algorithm>
#include <optional>
#include <utility>

#include "base/containers/span.h"
#include "base/functional/bind.h"
#include "base/functional/callback_helpers.h"
#include "base/json/json_reader.h"
#include "base/json/json_writer.h"
#include "base/values.h"
#include "content/public/browser/storage_partition.h"
#include "net/base/isolation_info.h"
#include "net/cookies/site_for_cookies.h"
#include "net/storage_access_api/status.h"
#include "net/traffic_annotation/network_traffic_annotation.h"
#include "services/network/public/cpp/constants.h"
#include "services/network/public/mojom/ip_address_space.mojom.h"
#include "services/network/public/mojom/network_context.mojom.h"

namespace {

// GitHub's messages are a few hundred bytes; anything far longer is not read.
constexpr size_t kMaxMessage = 64 * 1024;
// As @github/alive-client: at most 25 channels in one subscribe.
constexpr size_t kPerMessage = 25;

constexpr net::NetworkTrafficAnnotationTag kTraffic =
    net::DefineNetworkTrafficAnnotation("arcla_github_live", R"(
      semantics {
        sender: "Arcla GitHub folder"
        description:
          "A GitHub folder in the sidebar keeps one connection to GitHub's "
          "live-update socket, the one github.com's own pages use, to hear "
          "at once when one of the folder's pull requests or issues changes "
          "or a notification comes, and then asks for the folder's list "
          "again."
        trigger:
          "The user has a GitHub folder whose pull requests or issues are "
          "known. It stays connected while the window is open."
        data:
          "The signed names of the channels to hear, which GitHub gave the "
          "pull requests' own pages."
        destination: WEBSITE
        internal {
          contacts { email: "noreply@arcla.invalid" }
        }
        user_data {
          type: ACCESS_TOKEN
        }
        last_reviewed: "2026-12-22"
      }
      policy {
        cookies_allowed: YES
        cookies_store: "user"
        setting: "Delete the GitHub folder (right-click it, Delete folder)."
        policy_exception_justification: "Not implemented."
      })");

}  // namespace

ArclaGithubLive::ArclaGithubLive(content::StoragePartition* partition,
                                 const url::Origin& site,
                                 PushedCallback pushed,
                                 StateCallback state)
    : partition_(partition),
      site_(site),
      pushed_(std::move(pushed)),
      state_changed_(std::move(state)),
      readable_watcher_(FROM_HERE, mojo::SimpleWatcher::ArmingPolicy::MANUAL),
      writable_watcher_(FROM_HERE,
                        mojo::SimpleWatcher::ArmingPolicy::MANUAL) {}

ArclaGithubLive::~ArclaGithubLive() = default;

void ArclaGithubLive::Set(const GURL& url, std::set<std::string> channels) {
  if (url.is_valid()) {
    url_ = url;
  }
  channels_ = std::move(channels);
  if (channels_.empty()) {
    retry_timer_.Stop();
    Drop();
    failures_ = 0;
    return;
  }
  if (state_ == State::kOpen) {
    std::vector<std::string> added, removed;
    for (const std::string& c : channels_) {
      if (!subscribed_.contains(c)) {
        added.push_back(c);
      }
    }
    for (const std::string& c : subscribed_) {
      if (!channels_.contains(c)) {
        removed.push_back(c);
      }
    }
    SendUnsubscribe(removed);
    SendSubscribe(added);
    return;
  }
  if (state_ == State::kIdle && !retry_timer_.IsRunning()) {
    Connect();
  }
}

void ArclaGithubLive::Connect() {
  if (state_ != State::kIdle || channels_.empty() || !url_.is_valid() ||
      !partition_) {
    return;
  }
  network::mojom::NetworkContext* context = partition_->GetNetworkContext();
  if (!context) {
    Retry();
    return;
  }
  state_ = State::kConnecting;
  auto handshake = handshake_.BindNewPipeAndPassRemote();
  handshake_.set_disconnect_handler(base::BindOnce(
      &ArclaGithubLive::OnPipeClosed, base::Unretained(this)));
  // As github.com's own pages connect: from the site, with its cookies.
  context->CreateWebSocket(
      url_, /*requested_protocols=*/{}, net::StorageAccessApiStatus::kNone,
      net::IsolationInfo::Create(net::IsolationInfo::RequestType::kOther,
                                 site_, site_,
                                 net::SiteForCookies::FromOrigin(site_)),
      /*additional_headers=*/{}, network::OriginatingProcessId::browser(),
      site_, network::mojom::ClientSecurityState::New(),
      network::mojom::kWebSocketOptionNone,
      net::MutableNetworkTrafficAnnotationTag(kTraffic), std::move(handshake),
      /*url_loader_network_observer=*/mojo::NullRemote(),
      /*auth_handler=*/mojo::NullRemote(),
      /*header_client=*/mojo::NullRemote(),
      /*throttling_profile_id=*/std::nullopt,
      network::GetNoOpNetworkRestrictionsId(),
      /*target_address_space=*/network::mojom::IPAddressSpace::kUnknown,
      /*target_network=*/std::nullopt);
}

void ArclaGithubLive::Drop() {
  const bool was_open = state_ == State::kOpen;
  state_ = State::kIdle;
  stable_timer_.Stop();
  socket_.reset();
  readable_watcher_.Cancel();
  readable_.reset();
  writable_watcher_.Cancel();
  writable_.reset();
  client_.reset();
  handshake_.reset();
  subscribed_.clear();
  outbox_.clear();
  written_ = 0;
  announced_ = false;
  reading_.clear();
  frame_left_ = 0;
  frame_last_ = false;
  too_long_ = false;
  paused_ = false;
  if (was_open) {
    state_changed_.Run(false);
  }
}

void ArclaGithubLive::Retry() {
  Drop();
  if (channels_.empty()) {
    return;
  }
  // 2 s, then twice as long each time, up to 5 minutes.
  const base::TimeDelta wait =
      std::min(base::Seconds(2) * (1 << std::min(failures_, 8)),
               base::Minutes(5));
  ++failures_;
  retry_timer_.Start(FROM_HERE, wait,
                     base::BindOnce(&ArclaGithubLive::Connect,
                                    weak_factory_.GetWeakPtr()));
}

void ArclaGithubLive::SendSubscribe(const std::vector<std::string>& channels) {
  for (size_t i = 0; i < channels.size(); i += kPerMessage) {
    base::DictValue subscribe;
    for (size_t j = i; j < std::min(channels.size(), i + kPerMessage); ++j) {
      subscribe.Set(channels[j], "");
      subscribed_.insert(channels[j]);
    }
    std::optional<std::string> text = base::WriteJson(
        base::DictValue().Set("subscribe", std::move(subscribe)));
    if (text) {
      SendText(std::move(*text));
    }
  }
}

void ArclaGithubLive::SendUnsubscribe(
    const std::vector<std::string>& channels) {
  for (size_t i = 0; i < channels.size(); i += kPerMessage) {
    base::ListValue list;
    for (size_t j = i; j < std::min(channels.size(), i + kPerMessage); ++j) {
      list.Append(channels[j]);
      subscribed_.erase(channels[j]);
    }
    std::optional<std::string> text = base::WriteJson(
        base::DictValue().Set("unsubscribe", std::move(list)));
    if (text) {
      SendText(std::move(*text));
    }
  }
}

void ArclaGithubLive::SendText(std::string text) {
  if (state_ != State::kOpen) {
    return;
  }
  outbox_.push_back(std::move(text));
  if (outbox_.size() == 1) {
    Write();
  }
}

void ArclaGithubLive::Write() {
  while (state_ == State::kOpen && !outbox_.empty()) {
    const std::string& head = outbox_.front();
    if (!announced_) {
      socket_->SendMessage(network::mojom::WebSocketMessageType::TEXT,
                           head.size());
      announced_ = true;
    }
    size_t wrote = 0;
    const MojoResult result =
        writable_->WriteData(base::as_byte_span(head).subspan(written_),
                             MOJO_WRITE_DATA_FLAG_NONE, wrote);
    if (result == MOJO_RESULT_SHOULD_WAIT) {
      writable_watcher_.ArmOrNotify();
      return;
    }
    if (result != MOJO_RESULT_OK) {
      Retry();
      return;
    }
    written_ += wrote;
    if (written_ < head.size()) {
      writable_watcher_.ArmOrNotify();
      return;
    }
    outbox_.erase(outbox_.begin());
    written_ = 0;
    announced_ = false;
  }
}

void ArclaGithubLive::OnWritable(MojoResult result,
                                 const mojo::HandleSignalsState&) {
  if (result != MOJO_RESULT_OK) {
    Retry();
    return;
  }
  Write();
}

void ArclaGithubLive::OnOpeningHandshakeStarted(
    network::mojom::WebSocketHandshakeRequestPtr) {}

void ArclaGithubLive::OnFailure(const std::string&, int, int) {
  Retry();
}

void ArclaGithubLive::OnConnectionEstablished(
    mojo::PendingRemote<network::mojom::WebSocket> socket,
    mojo::PendingReceiver<network::mojom::WebSocketClient> client_receiver,
    network::mojom::WebSocketHandshakeResponsePtr,
    mojo::ScopedDataPipeConsumerHandle readable,
    mojo::ScopedDataPipeProducerHandle writable) {
  if (state_ != State::kConnecting) {
    return;
  }
  socket_.Bind(std::move(socket));
  readable_ = std::move(readable);
  writable_ = std::move(writable);
  readable_watcher_.Watch(
      readable_.get(), MOJO_HANDLE_SIGNAL_READABLE,
      MOJO_TRIGGER_CONDITION_SIGNALS_SATISFIED,
      base::BindRepeating(&ArclaGithubLive::OnReadable,
                          base::Unretained(this)));
  writable_watcher_.Watch(
      writable_.get(), MOJO_HANDLE_SIGNAL_WRITABLE,
      MOJO_TRIGGER_CONDITION_SIGNALS_SATISFIED,
      base::BindRepeating(&ArclaGithubLive::OnWritable,
                          base::Unretained(this)));
  client_.Bind(std::move(client_receiver));
  handshake_.set_disconnect_handler(base::DoNothing());
  client_.set_disconnect_handler(base::BindOnce(
      &ArclaGithubLive::OnPipeClosed, base::Unretained(this)));
  socket_->StartReceiving();
  state_ = State::kOpen;
  // The wait before a reconnect starts again only once the socket has stayed
  // open: one that is closed as soon as it opens is retried ever later.
  stable_timer_.Start(FROM_HERE, base::Seconds(30),
                      base::BindOnce(
                          [](base::WeakPtr<ArclaGithubLive> self) {
                            if (self) {
                              self->failures_ = 0;
                            }
                          },
                          weak_factory_.GetWeakPtr()));
  SendSubscribe(std::vector<std::string>(channels_.begin(), channels_.end()));
  // Told after the subscription went out: the page asks for its lists again,
  // for what changed while there was no connection.
  state_changed_.Run(true);
}

void ArclaGithubLive::OnDataFrame(bool finish,
                                  network::mojom::WebSocketMessageType type,
                                  uint64_t data_len) {
  if (state_ != State::kOpen) {
    return;
  }
  if (type == network::mojom::WebSocketMessageType::BINARY) {
    too_long_ = true;  // Not GitHub's: read and dropped.
  }
  if (reading_.size() + data_len > kMaxMessage) {
    too_long_ = true;
  }
  frame_left_ = data_len;
  frame_last_ = finish;
  if (frame_left_ > 0) {
    client_.Pause();
    paused_ = true;
  }
  ReadFrame();
}

void ArclaGithubLive::OnReadable(MojoResult result,
                                 const mojo::HandleSignalsState&) {
  if (result != MOJO_RESULT_OK) {
    Retry();
    return;
  }
  ReadFrame();
}

void ArclaGithubLive::ReadFrame() {
  while (frame_left_ > 0) {
    char buffer[4096];
    const size_t want = std::min(frame_left_, sizeof(buffer));
    size_t got = 0;
    const MojoResult result = readable_->ReadData(
        MOJO_READ_DATA_FLAG_NONE,
        base::as_writable_byte_span(buffer).first(want), got);
    if (result == MOJO_RESULT_SHOULD_WAIT) {
      readable_watcher_.ArmOrNotify();
      return;
    }
    if (result != MOJO_RESULT_OK) {
      Retry();
      return;
    }
    if (!too_long_) {
      reading_.append(buffer, got);
    }
    frame_left_ -= got;
  }
  if (paused_) {
    paused_ = false;
    client_.Resume();
  }
  if (frame_last_) {
    std::string text;
    text.swap(reading_);
    const bool skip = too_long_;
    too_long_ = false;
    frame_last_ = false;
    if (!skip) {
      OnMessage(text);
    }
  }
}

void ArclaGithubLive::OnMessage(const std::string& text) {
  std::optional<base::Value> value = base::JSONReader::Read(
      text, base::JSON_PARSE_CHROMIUM_EXTENSIONS);
  if (!value || !value->is_dict()) {
    return;
  }
  const std::string* e = value->GetDict().FindString("e");
  const std::string* ch = value->GetDict().FindString("ch");
  if (e && *e == "msg" && ch && !ch->empty() && ch->size() < 256) {
    pushed_.Run(*ch);
  }
}

void ArclaGithubLive::OnDropChannel(bool, uint16_t, const std::string&) {
  Retry();
}

void ArclaGithubLive::OnClosingHandshake() {}

void ArclaGithubLive::OnPipeClosed() {
  Retry();
}
