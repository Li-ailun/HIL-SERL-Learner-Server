#!/usr/bin/env python3
#人类在环监督+RL（不导入bc训练出的权重）

# 1. Learner 模式（训练网络参数-生成权重）
# --learner=True

# 作用是：
# 启动后台训练服务
# 维护两个 buffer
# 一个是在线探索经验 replay_buffer，一个是专家/人工干预经验 demo_buffer
# 按 50% 在线数据 + 50% demo 数据 混合采样
# 在 GPU/JAX 上持续更新 SAC 网络
# 定期发布最新参数给 Actor
# 定期保存 checkpoint。


# 2. Actor 模式（接受数据-传给learn）
# --actor=True

# 作用是：
# 连接真实环境
# 执行策略动作
# 接收 VR 干预
# 把在线经验推送给 Learner
# 把人工干预阶段的数据单独推给 demo_buffer
# 定期把本地缓存保存成 buffer/*.pkl 和 demo_buffer/*.pkl。


# 3. Actor 评估模式（状态输入-加载权重-输出动作）
# --actor=True --eval_checkpoint_step=xxx --eval_n_trajs=N

# 作用是：
# 不参与训练
# 只加载某一步 checkpoint
# 在真实环境中做纯推理评估
# 统计成功率和耗时。

#####################################################################
# python train_rlpd.py \
#   --exp_name=galaxea_usb_insertion_single \
#   --learner=True \
#   --ip=localhost \
#   --demo_path=./demo_data_single \
#   --checkpoint_path=./rlpd_checkpoints_single \
#   --debug=True

# python train_rlpd.py \
#   --exp_name=galaxea_usb_insertion_single \
#   --actor=True \
#   --ip=localhost \
#   --checkpoint_path=./rlpd_checkpoints_single \
#   --debug=True


#含义
  # 1,--learner=True
# 启动 Learner 端。负责训练和参数更新。

# 2,--actor=True
  # 启动 Actor 端。负责真机交互和数据采集。

# 3,--ip=...
  # Actor 连接 Learner 的地址；单机就写 localhost，但一般都笔记本通讯actor，服务器训练learner，所以很少单击，除非服务器或者实验机上负责actor+learner。
  # Learner 的这个参数基本没用，不设置也可以，随便设置也可以

  # Actor 的这个参数非常重要，Actor必须找到Learner，ip必须是服务器真实可访问的ip或域名
           #--ip=service.qich.top  （域名）
           #--ip=192.168.4.220  （服务器对外默认域名）(通过ip route get 1.1.1.1查询)
# 4,--demo_path=  ./demo_data \
  # Learner 启动时加载初始 demo 数据，灌进 demo_buffer。

# 5,--checkpoint_path=  ./rlpd_checkpoints \
  # 保存和读取：

  # checkpoint
  # buffer/*.pkl
  # demo_buffer/*.pkl

# 7,  --eval_checkpoint_step= n   （和）
  # 大于 0 就进入  actor评估模式，不做训练采集。
  # 只评估第n步生成的权重
  # = 0 或者不写默认  learn或者actor模式

# 8,  --eval_n_trajs=...
  # 评估时跑多少条 episode。

# 9,  --save_video=True/False
  # 评估时是否保存视频。你的 config.py 已经支持这个参数一路传进去。

# 10, --debug=True（False或者不输入debug则默认wandb记录）
  # 关闭 wandb 上传，适合先本地调通


########################################################################

#################################################
#功能配置
#reward功能：
#train_rlpd.py actor 训练：通常应该开 classifier，因为 RLPD 训练需要奖励信号


# (1)Learner 不该碰真机、
# (2)Actor 训练要保留 VR 干预、
# (3)Actor 评估不要 VR，但保留 ROS/相机/分类器。

####################################################


##需要

#进入服务器conda环境：conda activate /home/hddData/User/lixiang/hilserl_workspace/conda_envs/hilserl_learner
#nvidia-smi
#export CUDA_VISIBLE_DEVICES=0,2  选择可用显卡，且显卡数量可把256整除
#python -c "import jax; print(jax.default_backend(), jax.devices())"

#cd home/hddData/User/lixiang/hilserl_workspace/HIL-SERL-Project/examples
# python train_rlpd.py   --exp_name=galaxea_usb_insertion_single   --learner=True   --ip=localhost   --demo_path=./demo_data_single   --checkpoint_path=./rlpd_checkpoints_single   --debug=True
#启动learner  启动成功后显示：
        #   demo buffer size: 202   #离线池大小（即录制的demos数据）
        #   online buffer size: 0   #在线池大小（即learner发给实机，实机执行后发出的数据+人类vr接管发出的数据）
        #   starting learner loop
        # Filling up replay buffer:   0%|     


#输出分析：
#输出一：learner 的 XLA warning 是正常现象，首次接受actor的数据需要编译，不是 bug。
#     （对应报错：All configs were filtered out ... Working around this by using the full hints set instead.）   

#输出二：learner: ... 429/1000000表示接收到actor发出的数据进行训练（0/1000000开始变化即表示learner开始训练）
#           429对应429step，此时做了429次模型的参数更新的含义。
#                    并不是表示actor还或者或者aotor传了多少数据
#            只要x/1000000的x不为0,则表现learner接受到了actor的数据，replay_buffer已经有足够可以训练的数据了
#               后续learner会不断从replay buffer（在线数据） 和 demo buffer（离线数据）里反复采样训练
#                    如果actor一中断，learner也随之中断，则说明learner根本没有正常运行，没有收集到足够数据
#shuchusan:Conversion for <class 'jax._src.sharding_impls.PositionalSharding'> has not been implemented.
#通常不影响当前训练主循环
#这个 warning 更像是：

# JAX / Orbax / 某个状态转换流程
# 遇到了 PositionalSharding
# 但没有实现对应的“转换/序列化/导出”逻辑

# 而不是“前向/反向训练本身失败”。

#最根本的办法是：

#把 PositionalSharding 改成新接口



# 最新合并版不需要再做“大逻辑回退”；
# 只要保持“actor 走修正版、learner 走修正版、合并两个修正版，整体结构继续贴近官方”，
# 当前还需要保留的偏离官方逻辑主要有 5 个：
# actor 预先强制 CPU、
# actor 先 demo 后 env、actor 不 replicate、
# learner checkpoint 判空、
# learner 提前 publish 初始网络。
# TrainerClient 统一成 wait_for_server=True +
# timeout_ms=10000/20000，
# 其余不用再向官方对齐。

#actor判定成功后，靠开始传输数据，会网络报错，learner等六七分钟才开始接收到在线数据，等待吧
#首步 6 分钟级别虽然偏慢，但仍可能是首次编译开销。


#当前版本环境下，官方直接保存/发布 sharded state 这件事不再稳。
#现在这个环境里，日志已经明确说明：

# PositionalSharding 已 deprecated
# 并且在转换时没有实现某些 path
# 最终导致你 learner 在 2000 附近卡住/像断开

import os
import sys
import glob
import time
import copy
import pickle as pkl
import threading


def _raw_flag_value(name: str, default=None):
    """在 absl flags 解析前，直接从 sys.argv 读取原始 flag 值。"""
    prefix = f"--{name}="
    for arg in sys.argv[1:]:
        if arg == f"--{name}":
            return True
        if arg.startswith(prefix):
            return arg[len(prefix):]
    return default


def _raw_flag_bool(name: str, default: bool = False) -> bool:
    value = _raw_flag_value(name, default)
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in ("true", "1", "yes", "y", "t")


def _is_actor_mode_from_argv() -> bool:
    return _raw_flag_bool("actor", False)


# ==============================================================
# 【GPU 版 Actor 预配置】
# --------------------------------------------------------------
# 目标：
# 1) 默认允许 actor 使用本地 GPU（例如笔记本 4060）
# 2) 保留开关：若本地 GPU 仍然报错，可通过 --force_actor_cpu=True 回退到 CPU
# 3) 这些环境变量必须写在 import jax 之前，否则不会生效
# ==============================================================
if _is_actor_mode_from_argv():
    force_actor_cpu = _raw_flag_bool("force_actor_cpu", False)
    actor_cuda_visible_devices = _raw_flag_value("actor_cuda_visible_devices", "0")
    actor_disable_preallocate = _raw_flag_bool("actor_disable_preallocate", True)
    actor_mem_fraction = _raw_flag_value("actor_mem_fraction", None)
    actor_jax_platforms = _raw_flag_value("actor_jax_platforms", None)

    if force_actor_cpu:
        os.environ["JAX_PLATFORMS"] = "cpu"
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
        os.environ["XLA_PYTHON_CLIENT_PREALLOCATE"] = "false"
    else:
        # 不强制写死成 cpu，让本地 actor 优先尝试 GPU。
        # 默认只暴露 1 张卡，避免笔记本/工作站误占多卡。
        if actor_cuda_visible_devices not in (None, "", "auto"):
            os.environ["CUDA_VISIBLE_DEVICES"] = str(actor_cuda_visible_devices)

        # 对笔记本 GPU，默认关闭预分配，减少一启动就吃满显存的概率。
        if actor_disable_preallocate:
            os.environ["XLA_PYTHON_CLIENT_PREALLOCATE"] = "false"

        if actor_mem_fraction not in (None, "", "0", 0):
            os.environ["XLA_PYTHON_CLIENT_MEM_FRACTION"] = str(actor_mem_fraction)

        # 只有在你显式传 --actor_jax_platforms=... 时才覆盖。
        # 默认不设置，让 JAX 自己选择可用后端（通常会优先 GPU）。
        if actor_jax_platforms not in (None, ""):
            os.environ["JAX_PLATFORMS"] = str(actor_jax_platforms)

import jax
import jax.numpy as jnp
import numpy as np
import tqdm
from absl import app, flags
from flax.training import checkpoints
from gymnasium import spaces
from gymnasium.wrappers.record_episode_statistics import RecordEpisodeStatistics
from natsort import natsorted

# ==============================================================
# SERL 强化学习算法核心组件
# ==============================================================
from serl_launcher.agents.continuous.sac import SACAgent
from serl_launcher.agents.continuous.sac_hybrid_single import SACAgentHybridSingleArm
from serl_launcher.agents.continuous.sac_hybrid_dual import SACAgentHybridDualArm
from serl_launcher.utils.timer_utils import Timer
from serl_launcher.utils.train_utils import concat_batches
from serl_launcher.utils.launcher import (
    make_sac_pixel_agent,
    make_sac_pixel_agent_hybrid_single_arm,
    make_sac_pixel_agent_hybrid_dual_arm,
    make_trainer_config,
    make_wandb_logger,
)
from serl_launcher.data.data_store import MemoryEfficientReplayBufferDataStore

# ==============================================================
# AgentLace RPC 通信框架
# ==============================================================
from agentlace.trainer import TrainerServer, TrainerClient
from agentlace.data.data_store import QueuedDataStore

# ==============================================================
# 路径配置
# ==============================================================
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

# ==============================================================
# 任务配置
# ==============================================================
from examples.galaxea_task.usb_pick_insertion_single.config import env_config

# ==============================================================
# Actor -> Learner 图像裁剪配置【你主要改这里】
# --------------------------------------------------------------
# 目的：
#   env 可以实际打开更多相机，用于 reward classifier 判断；
#   但 actor 传给 learner / 写入 RLPD buffer 的 observation 只保留策略训练需要的相机。
#
# 推荐例子：
#   ENV_IMAGE_KEYS      = ["head_rgb", "left_wrist_rgb", "right_wrist_rgb"]  # 任务 config 里
#   classifier_keys     = ["left_wrist_rgb"]                                # 奖励只看左腕
#   image_keys          = ["head_rgb", "right_wrist_rgb"]                    # 策略只看头部+右腕
#   ACTOR_TO_LEARNER_IMAGE_KEYS = ["head_rgb", "right_wrist_rgb"]           # 只上传/保存头部+右腕
#
# 可选值：
#   None:
#       自动使用具体任务 config.image_keys。
#   ["head_rgb", "right_wrist_rgb"]:
#       显式指定 actor 传给 learner 的图像 key。
#   "all":
#       不裁剪图像，actor 把 env obs 里的所有图像都传给 learner。
#
# 注意：
#   这里只控制 RLPD buffer / actor->learner 传输内容；
#   不控制 env 实际打开哪些相机，也不影响 reward classifier 在 env.step() 里用 left_wrist_rgb 算奖励。
# ==============================================================
ACTOR_TO_LEARNER_IMAGE_KEYS = None
ACTOR_TO_LEARNER_EXTRA_OBS_KEYS = ["state"]
ACTOR_TO_LEARNER_STRICT_KEYS = True


FLAGS = flags.FLAGS

# 基础实验配置
flags.DEFINE_string("exp_name", "galaxea_usb_insertion", "Experiment name.")
#"Random seed. 控制 JAX / numpy / replay sampling 等随机性。"
flags.DEFINE_integer("seed", 42, "Random seed.")

#启动actor/learner。ip是什么
flags.DEFINE_boolean("learner", False, "Whether this process is the learner.")
flags.DEFINE_boolean("actor", False, "Whether this process is the actor.")
flags.DEFINE_string("ip", "localhost", "IP address of the learner.")

#demos存放路径，保存ckpt路径
flags.DEFINE_multi_string("demo_path", None, "Path(s) to demo data for learner bootstrap.")
flags.DEFINE_string("checkpoint_path", "./rlpd_checkpoints", "Path to save checkpoints / buffers.")

#actor评估，0表示不评估，"如果设成 2000，则加载 checkpoint_2000 做评估。"
flags.DEFINE_integer("eval_checkpoint_step", 0, "Step to evaluate the checkpoint.")
#"为 0 表示不评估。"，"如果 >0，会跑指定条数评估轨迹。"
flags.DEFINE_integer("eval_n_trajs", 0, "Number of trajectories to evaluate.")
#评估时是否保存视频；真实训练时一般 False，避免额外 IO 卡顿。"
flags.DEFINE_boolean("save_video", False, "Save evaluation videos.")
flags.DEFINE_boolean("debug", False, "Debug mode, disable wandb upload.")
# "每隔多少 step 打印一次调试信息。"
#"建议：调试用 1，正式训练用 20 或 50。"
flags.DEFINE_integer("print_period", 1, "How often to print actor/learner debug lines.")
# "actor 请求 learner 网络参数时的超时时间。" "网络不稳定可以增大，比如 30000。"
flags.DEFINE_integer("request_timeout_ms", 15000, "TrainerClient REQ/REP timeout in milliseconds.")
# "actor 每隔多少环境 step 主动拉取一次 learner 最新网络。" 
# "数值越小，网络更新越及时，但通信更频繁,动作也更卡顿。" 
flags.DEFINE_integer("client_update_period", 10, "How many actor env steps between explicit client.update() calls.")
#"actor 后台线程拉取网络的时间间隔。" "0.5 表示每 0.5 秒尝试更新一次。"
flags.DEFINE_float("client_update_interval_sec", 0.5, "Background interval in seconds for non-blocking client.update() on actor.")
#   "True 表示 actor 用后台线程非阻塞更新网络，通常更流畅。"
# "False 表示只在主循环里更新，调试时更直观但可能卡 step。"
flags.DEFINE_boolean("client_update_background", True, "Whether to run client.update() in a background thread on actor.")
#  "learner 在等待 replay buffer 满足 training_starts 前，"
#   "每隔多少秒重新发布一次当前网络给 actor。"
flags.DEFINE_integer("warmup_publish_period_s", 5, "How often learner re-publishes current network during replay warmup.")
#"为 0 表示使用默认端口。"
#  "如果要手动指定 REQ/REP 端口，例如 5588，就设为 5588。"
flags.DEFINE_integer("trainer_port", 0, "Override TrainerConfig.port_number when > 0.")
# "为 0 表示使用默认广播端口。"
# "如果要手动指定 broadcast 端口，例如 5589，就设为 5589。"
flags.DEFINE_integer("trainer_broadcast_port", 0, "Override TrainerConfig.broadcast_port when > 0.")
#"True 时启动时打印 trainer 端口、广播端口、ip 等配置。"
#"建议一直保持 True，方便检查 SSH 隧道和端口是否对上。"
flags.DEFINE_boolean("print_trainer_config", True, "Print resolved trainer config and ports.")
# "True 表示减少普通 step debug 输出，只保留关键日志。"
# "False 表示输出更详细，适合排查 actor/learner 通讯、reward、action、buffer 问题。"
flags.DEFINE_boolean("minimal_logs", True, "Only keep the most important logs.")
# "True 会强制 actor 用 CPU。" "如果 actor GPU OOM 或 CUDA 环境异常，可以临时设 True。"
flags.DEFINE_boolean("force_actor_cpu", False, "Force actor to run on CPU even if a local GPU is available.")
# "'0' 表示 actor 使用第 0 张 GPU。"，本地笔记本只有一张显卡
flags.DEFINE_string("actor_cuda_visible_devices", "0", "CUDA_VISIBLE_DEVICES used by actor before importing JAX. Use auto or empty to leave unchanged.")
#"True 可以避免 JAX 一启动就占满显存，推荐 actor 端保持 True。"
flags.DEFINE_boolean("actor_disable_preallocate", True, "Disable JAX GPU memory preallocation on actor to reduce laptop GPU OOM risk.")
# "例如设 0.3 表示 actor 最多预留约 30% 显存。"
flags.DEFINE_float("actor_mem_fraction", 0.0, "Optional XLA_PYTHON_CLIENT_MEM_FRACTION for actor when > 0.")
#"例如 'cuda' 强制用 GPU，'cpu' 强制用 CPU。"
#"空字符串表示让 JAX 自动选择。"
flags.DEFINE_string("actor_jax_platforms", "", "Optional JAX_PLATFORMS override for actor, e.g. 'cuda' or 'cpu'. Empty means let JAX auto-select.")
# "True 时如果 actor 没跑在 GPU 上，会打印警告。"
flags.DEFINE_boolean("actor_expect_gpu", True, "Warn if actor does not start on GPU.")

flags.DEFINE_string(
    "actor_to_learner_image_keys",
    "",
    (
        "Comma-separated image keys stored/sent from actor to learner, e.g. "
        "'head_rgb,right_wrist_rgb'. Empty means use ACTOR_TO_LEARNER_IMAGE_KEYS at top; "
        "'config' means use config.image_keys; 'all' means do not prune images."
    ),
)
flags.DEFINE_boolean(
    "actor_to_learner_strict_keys",
    True,
    "If True, raise error when selected actor_to_learner_image_keys are missing from obs.",
)


# ==============================================================
# 【说明】
# --------------------------------------------------------------
# 这里暂时继续保留 PositionalSharding，是为了先保持你当前能跑通的行为。
# 后续如果要进一步和新版 JAX 靠齐，可以整体迁移到 NamedSharding。
# ==============================================================
devices = jax.local_devices()
num_devices = len(devices)
sharding = jax.sharding.PositionalSharding(devices)


def print_green(x):
    print("\033[92m {}\033[00m".format(x))


def print_yellow(x):
    print("\033[93m {}\033[00m".format(x))


def _suggest_ssh_forward_command(reqrep_port: int, broadcast_port: int) -> str:
    return (
        f"ssh -p 2122 -L {reqrep_port}:localhost:{reqrep_port} "
        f"-L {broadcast_port}:localhost:{broadcast_port} lixiang@service.qich.top"
    )


def print_blue(x):
    print("\033[94m {}\033[00m".format(x))


def print_red(x):
    print("\033[91m {}\033[00m".format(x))


def _log_enabled(kind: str) -> bool:
    if not getattr(FLAGS, "minimal_logs", False):
        return True
    keep = {
        "main",
        "checkpoint",
        "actor_network",
        "actor_episode",
        "actor_warning",
        "actor_error",
        "learner_publish",
        "learner_step",
        "learner_checkpoint",
        "learner_env",
    }
    return kind in keep


def _log_info(kind: str, msg: str, color: str = "blue"):
    if not _log_enabled(kind):
        return
    fn = {
        "blue": print_blue,
        "green": print_green,
        "yellow": print_yellow,
        "red": print_red,
    }.get(color, print)
    fn(msg)


def _as_python_scalar(x):
    arr = np.asarray(x)
    if arr.size == 0:
        raise ValueError("empty array cannot be converted to scalar")
    return arr.reshape(-1)[0].item()


def _safe_float(x, default=0.0):
    try:
        return float(_as_python_scalar(x))
    except Exception:
        return default


def _safe_int(x, default=0):
    try:
        return int(_as_python_scalar(x))
    except Exception:
        return default


def _trainer_config_dict(cfg):
    out = {}
    for name in dir(cfg):
        if name.startswith("_"):
            continue
        try:
            value = getattr(cfg, name)
        except Exception:
            continue
        if callable(value):
            continue
        if isinstance(value, (int, float, str, bool, type(None), list, tuple, dict)):
            out[name] = value
    return out


def _build_trainer_config():
    cfg = make_trainer_config()
    if FLAGS.trainer_port > 0 and hasattr(cfg, "port_number"):
        cfg.port_number = FLAGS.trainer_port
    if FLAGS.trainer_broadcast_port > 0 and hasattr(cfg, "broadcast_port"):
        cfg.broadcast_port = FLAGS.trainer_broadcast_port
    return cfg


def _log_trainer_config(cfg, role):
    if not FLAGS.print_trainer_config or FLAGS.minimal_logs:
        return
    cfg_dict = _trainer_config_dict(cfg)
    print_blue(f"[{role}-trainer-config] {cfg_dict}")


def _tree_debug_signature(tree, max_leaves=8, elems_per_leaf=8):
    """
    生成一个轻量级参数指纹，方便对齐 learner publish 和 actor recv。
    不追求密码学哈希，只追求调试时稳定、便宜、可读。
    """
    leaves, _ = jax.tree_util.tree_flatten(tree)

    sampled = []
    total_params = 0
    leaf_shapes = []

    for idx, leaf in enumerate(leaves):
        arr = np.asarray(leaf)
        total_params += int(arr.size)
        if idx < max_leaves:
            leaf_shapes.append(tuple(arr.shape))
            if arr.size > 0:
                flat = arr.reshape(-1)
                sampled.extend(flat[:elems_per_leaf].astype(np.float64).tolist())

    sample_arr = np.asarray(sampled, dtype=np.float64) if sampled else np.zeros((1,), dtype=np.float64)
    checksum = float(sample_arr.sum())
    abs_mean = float(np.mean(np.abs(sample_arr)))
    sample_std = float(np.std(sample_arr))

    return {
        "leaf_count": len(leaves),
        "total_params": total_params,
        "checksum": checksum,
        "abs_mean": abs_mean,
        "sample_std": sample_std,
        "sample_head": [round(float(x), 6) for x in sample_arr[:6]],
        "leaf_shapes": leaf_shapes[:4],
    }


def _format_signature(sig):
    return (
        f"leafs={sig['leaf_count']}, total_params={sig['total_params']}, "
        f"checksum={sig['checksum']:.6f}, abs_mean={sig['abs_mean']:.6f}, "
        f"sample_std={sig['sample_std']:.6f}, head={sig['sample_head']}, shapes={sig['leaf_shapes']}"
    )


def _extract_episode_debug_info(info):
    episode = info.get("episode", {}) if isinstance(info, dict) else {}

    ep_return = _safe_float(episode.get("r", episode.get("return", 0.0)))

    raw_success = info.get(
        "success",
        info.get(
            "is_success",
            info.get("succeed", 0.0),
        ),
    )

    success = max(
        _safe_float(raw_success, 0.0),
        float(ep_return > 0.0),
    )

    return {
        "return": ep_return,
        "length": _safe_int(episode.get("l", episode.get("length", 0)), 0),
        "duration": _safe_float(episode.get("t", episode.get("time", 0.0))),
        "success": success,
        "intervention_count": _safe_int(episode.get("intervention_count", 0), 0),
        "intervention_steps": _safe_int(episode.get("intervention_steps", 0), 0),
    }


def _block_until_ready_tree(tree):
    """
    递归等待 pytree 里的设备数组 ready。
    避免在 publish/save 时隐式触发大规模异步同步。
    """
    def _block(x):
        if hasattr(x, "block_until_ready"):
            x.block_until_ready()
        return x

    return jax.tree_util.tree_map(_block, tree)


def _to_host_pytree(tree):
    """
    把 pytree 中的 jax/sharded 数组安全转成 host numpy。
    这是修复 PositionalSharding 转换 warning / 卡死的关键。
    """
    def _convert(x):
        if isinstance(x, (jax.Array, jnp.ndarray)):
            return np.asarray(jax.device_get(x))
        return x

    return jax.tree_util.tree_map(_convert, tree)


def _to_loggable_pytree(tree):
    """
    给 wandb / 普通日志用：
    标量转 python scalar，非标量转 numpy。
    """
    def _convert(x):
        if isinstance(x, (jax.Array, jnp.ndarray)):
            x = np.asarray(jax.device_get(x))
            if x.shape == ():
                return x.item()
            return x
        return x

    return jax.tree_util.tree_map(_convert, tree)


def _publish_network_to_actor(server, params, *, reason="periodic_update", step=None):
    """
    先把分片 params 拉回 host，再发给 actor，并打印参数指纹。
    这样 learner/actor 两端能肉眼确认是不是同一版网络。
    """
    t0 = time.time()
    params = _block_until_ready_tree(params)
    params = _to_host_pytree(params)
    sig = _tree_debug_signature(params)
    server.publish_network(params)
    dt = time.time() - t0
    _log_info(
        "learner_publish",
        f"[learner-network-publish] reason={reason}, step={step}, cost={dt:.3f}s, {_format_signature(sig)}",
        "blue",
    )
    return sig


def _save_checkpoint_host(checkpoint_path, state, step, keep=100):
    """
    保存前先把分片 state 拉回 host numpy，再写 checkpoint。
    这是修复 2000 step 左右卡住/断开的关键。
    """
    t0 = time.time()
    state = _block_until_ready_tree(state)
    state = _to_host_pytree(state)
    sig = _tree_debug_signature(state.params if hasattr(state, "params") else state)
    checkpoints.save_checkpoint(
        os.path.abspath(checkpoint_path),
        state,
        step=step,
        keep=keep,
    )
    dt = time.time() - t0
    _log_info(
        "learner_checkpoint",
        f"[learner-checkpoint-save] step={step}, cost={dt:.3f}s, path={os.path.abspath(checkpoint_path)}, {_format_signature(sig)}",
        "blue",
    )


# ==============================================================
# 夹爪三值对齐辅助函数
# --------------------------------------------------------------
# 目标：
# 1) 在线 transition 的 action[6] 与“三值 demos”完全对齐
# 2) 语义改成：
#      -1 = close event
#       0 = hold / no-op
#      +1 = open event
# 3) 不再写入“中间区保持上一标签”的二值状态流
# ==============================================================

def extract_gripper_feedback_from_obs(obs):
    """
    从 obs["state"] 提取夹爪反馈量程。
    兼容：
    1) state 是 dict，含 right_gripper / gripper
    2) state 是 ndarray，单臂常见最后一维为 gripper
    """
    if obs is None or "state" not in obs:
        return None

    state = obs["state"]

    if isinstance(state, dict):
        for key in ["right_gripper", "left_gripper", "gripper", "state/right_gripper", "state/left_gripper"]:
            if key in state:
                arr = np.asarray(state[key]).reshape(-1)
                if arr.size > 0:
                    return float(arr[-1])

        for key, val in state.items():
            if "gripper" in str(key).lower():
                arr = np.asarray(val).reshape(-1)
                if arr.size > 0:
                    return float(arr[-1])
        return None

    arr = np.asarray(state)
    while arr.ndim > 1:
        arr = arr[-1]
    arr = arr.reshape(-1)
    if arr.size == 0:
        return None

    return float(arr[-1])


def infer_stable_gripper_state_from_feedback(
    gripper_feedback,
    prev_state,
    close_max=30.0,
    open_min=70.0,
):
    """
    将反馈量程映射为稳定夹爪状态：
      -1 -> 当前稳定为闭合
      +1 -> 当前稳定为张开
      中间区 -> 保持上一稳定状态
    """
    if gripper_feedback is None:
        return prev_state

    x = float(gripper_feedback)

    if x <= close_max:
        return -1
    if x >= open_min:
        return +1

    return prev_state


def rewrite_single_arm_gripper_action_to_three_value(action, obs, next_obs, prev_stable_state):
    """
    用 obs -> next_obs 的夹爪反馈变化，把单臂 action[6] 改写成三值事件流：
      -1 = close event
       0 = hold
      +1 = open event

    注意：
    这里保存的是“这一帧发生了什么夹爪事件”，不是“当前夹爪状态是什么”。
    """
    action = np.asarray(action, dtype=np.float32).copy()

    if action.shape[0] != 7:
        return action, prev_stable_state

    prev_feedback = extract_gripper_feedback_from_obs(obs)
    next_feedback = extract_gripper_feedback_from_obs(next_obs)

    prev_state = infer_stable_gripper_state_from_feedback(
        prev_feedback,
        prev_stable_state,
    )
    next_state = infer_stable_gripper_state_from_feedback(
        next_feedback,
        prev_state,
    )

    gripper_event = 0.0
    if prev_state is not None and next_state is not None:
        if prev_state == +1 and next_state == -1:
            gripper_event = -1.0   # close event
        elif prev_state == -1 and next_state == +1:
            gripper_event = +1.0   # open event
        else:
            gripper_event = 0.0    # hold / no-op
    else:
        gripper_event = 0.0

    action[6] = np.float32(gripper_event)
    return action, next_state


def map_single_arm_exec_action_to_hardware(
    action,
    prev_hw_cmd,
    close_cmd=10.0,
    open_cmd=80.0,
    deadband=0.5,
):
    """
    把训练/策略空间里的单臂 gripper 三值动作，映射成调试/辅助用的真机执行值。

    三值语义：
      -1 = close event -> close_cmd
       0 = hold        -> 保持上一硬件状态
      +1 = open event  -> open_cmd

    兼容：
    - 如果传进来的 action[6] 本身已经是 0~100 的硬件值，就直接透传。
    """
    action = np.asarray(action, dtype=np.float32).copy()

    if action.shape[0] != 7:
        return action, prev_hw_cmd

    grip = float(action[6])

    # 已经是硬件量程值：直接透传
    if 0.0 <= grip <= 100.0 and abs(grip) > 5.0:
        hw_cmd = grip
    else:
        if grip >= deadband:
            hw_cmd = open_cmd
        elif grip <= -deadband:
            hw_cmd = close_cmd
        else:
            hw_cmd = prev_hw_cmd

    exec_action = action.copy()
    exec_action[6] = np.float32(hw_cmd)
    return exec_action, float(hw_cmd)


def build_single_arm_open_exec_action_like(action):
    """
    用于 reset 后初始化“上一夹爪执行值”。
    这里只关心 gripper 默认保持张开。
    """
    action = np.asarray(action, dtype=np.float32).copy()
    if action.shape[0] == 7:
        action[6] = 80.0
    return action


def describe_gripper_three_value(x):
    """
    仅用于打印：
      -1 -> close(-1)
       0 -> hold(0)
      +1 -> open(+1)
    """
    x = float(x)
    if x <= -0.5:
        return "close(-1)"
    if x >= 0.5:
        return "open(+1)"
    return "hold(0)"


# ==============================================================
# 动作归一化 / 存储清洗
# --------------------------------------------------------------
# 统一约定：
#   单臂动作 action.shape = (7,)
#   action[:6]  永远保存为归一化动作，范围 [-1, 1]
#   action[6]   永远保存为夹爪三值事件：-1 / 0 / +1
#
# 重要：
#   这里不依赖 env.action_space.low/high。
#   你当前 action_space 可能是 Box(-inf, inf)，所以必须显式 clip。
#
# 幂等性：
#   clip(clip(x)) == clip(x)
#   三值化(三值化(g)) == 三值化(g)
#   因此 demo 录制、actor 写 buffer、learner 加载 demo/buffer 时多做几次保险不会把动作越变越小。
# ==============================================================
ARM_ACTION_LOW = -1.0
ARM_ACTION_HIGH = 1.0


def sanitize_single_arm_action_for_storage(
    action,
    *,
    quantize_gripper=True,
    source="unknown",
    return_changed=False,
):
    """
    将要写入 replay/demo buffer 的单臂 action 统一成训练需要的格式。

    参数：
      action:
        任意 array-like，期望最终是一维 7 维。
      quantize_gripper:
        True  -> action[6] 强制三值化为 -1 / 0 / +1。
        False -> action[6] 只 clip 到 [-1,1]，用于进入 gripper rewrite 前的中间态。
      source:
        仅用于调试标记。
      return_changed:
        True 时返回 (clean_action, changed, was_out_of_range)。

    返回：
      clean_action 或 (clean_action, changed, was_out_of_range)
    """
    a = np.asarray(action, dtype=np.float32).reshape(-1).copy()

    # 目前你的任务是单臂 7 维。其他维度不强行处理，避免误伤双臂/旧任务。
    if a.shape[0] != 7:
        if return_changed:
            return a.astype(np.float32), False, False
        return a.astype(np.float32)

    before = a.copy()

    # 前 6 维是归一化末端增量动作，必须限制在 [-1,1]。
    a[:6] = np.clip(a[:6], ARM_ACTION_LOW, ARM_ACTION_HIGH)

    # 第 7 维是夹爪。
    if quantize_gripper:
        g = float(a[6])
        if g <= -0.5:
            a[6] = -1.0
        elif g >= 0.5:
            a[6] = 1.0
        else:
            a[6] = 0.0
    else:
        a[6] = np.clip(a[6], ARM_ACTION_LOW, ARM_ACTION_HIGH)

    was_out_of_range = bool(np.any(np.abs(before[:6]) > 1.0001))
    changed = bool(not np.allclose(before, a, atol=1e-6, rtol=1e-6))

    if return_changed:
        return a.astype(np.float32), changed, was_out_of_range
    return a.astype(np.float32)


def sanitize_transition_action_for_storage(
    transition,
    *,
    source="transition",
    return_changed=False,
):
    """
    清洗单条 transition["actions"]。
    用于：
      1) actor 在线写 replay buffer 前
      2) learner 加载 demo pkl 前
      3) learner 加载历史 checkpoint buffer 前
    """
    trans = copy.deepcopy(transition)

    if "actions" not in trans:
        if return_changed:
            return trans, False, False
        return trans

    clean_action, changed, was_out_of_range = sanitize_single_arm_action_for_storage(
        trans["actions"],
        quantize_gripper=True,
        source=source,
        return_changed=True,
    )
    trans["actions"] = clean_action

    if return_changed:
        return trans, changed, was_out_of_range
    return trans


def sanitize_transition_list_for_storage(
    transitions,
    *,
    source="transitions",
    print_summary=True,
):
    """
    批量清洗 transition 列表，并返回干净列表。
    """
    clean = []
    changed_count = 0
    out_of_range_count = 0

    for idx, transition in enumerate(transitions):
        trans, changed, was_out_of_range = sanitize_transition_action_for_storage(
            transition,
            source=f"{source}[{idx}]",
            return_changed=True,
        )
        clean.append(trans)
        changed_count += int(changed)
        out_of_range_count += int(was_out_of_range)

    if print_summary:
        _log_info(
            "main",
            f"[action-sanitize] source={source}, n={len(transitions)}, "
            f"changed={changed_count}, arm_out_of_range={out_of_range_count}",
            "yellow" if out_of_range_count > 0 else "green",
        )

    return clean


def print_action_sanitize_summary(transitions, *, name="transitions"):
    """
    轻量打印动作范围，方便你肉眼确认。
    """
    if not transitions:
        _log_info("main", f"[action-sanitize-summary] {name}: empty", "yellow")
        return

    actions = []
    for t in transitions:
        if isinstance(t, dict) and "actions" in t:
            a = np.asarray(t["actions"], dtype=np.float32).reshape(-1)
            if a.shape[0] == 7:
                actions.append(a)

    if not actions:
        _log_info("main", f"[action-sanitize-summary] {name}: no 7-dim actions", "yellow")
        return

    arr = np.stack(actions, axis=0)
    arm_absmax = float(np.max(np.abs(arr[:, :6])))
    global_min = float(np.min(arr))
    global_max = float(np.max(arr))
    global_absmax = float(np.max(np.abs(arr)))
    g = arr[:, 6]

    _log_info(
        "main",
        f"[action-sanitize-summary] {name}: n={len(actions)}, "
        f"global_min={global_min:.6f}, global_max={global_max:.6f}, global_absmax={global_absmax:.6f}, "
        f"arm_absmax={arm_absmax:.6f}, "
        f"gripper_close={int(np.sum(g < -0.5))}, "
        f"gripper_hold={int(np.sum(np.abs(g) <= 0.5))}, "
        f"gripper_open={int(np.sum(g > 0.5))}",
        "green" if arm_absmax <= 1.0001 else "red",
    )


# ==============================================================
# Actor -> Learner observation 裁剪辅助
# --------------------------------------------------------------
# 只裁剪“写入 replay/demo buffer、传给 learner”的 observation。
# env 内部仍然保留 ENV_IMAGE_KEYS 里的完整图像，所以 reward classifier 可以继续用不同相机。
# ==============================================================

DEFAULT_KNOWN_IMAGE_KEYS = {
    "head_rgb",
    "left_wrist_rgb",
    "right_wrist_rgb",
}


def _parse_comma_keys(value):
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return [str(x).strip() for x in value if str(x).strip()]
    value = str(value).strip()
    if value == "":
        return None
    if value.lower() in ("none", "config", "default"):
        return None
    if value.lower() in ("all", "*"):
        return "all"
    return [x.strip() for x in value.split(",") if x.strip()]


def resolve_actor_to_learner_image_keys(config):
    """
    解析 actor 最终上传/保存哪些图像。

    优先级：
      1) 命令行 --actor_to_learner_image_keys
      2) 文件顶部 ACTOR_TO_LEARNER_IMAGE_KEYS
      3) config.image_keys
    """
    cli_value = _parse_comma_keys(getattr(FLAGS, "actor_to_learner_image_keys", ""))

    if cli_value == "all":
        return "all"
    if cli_value is not None:
        return cli_value

    top_value = _parse_comma_keys(ACTOR_TO_LEARNER_IMAGE_KEYS)
    if top_value == "all":
        return "all"
    if top_value is not None:
        return top_value

    return list(getattr(config, "image_keys", []))



def validate_actor_to_learner_image_keys(config, actor_to_learner_image_keys):
    """
    actor_to_learner_image_keys 必须至少覆盖 config.image_keys。
    因为 policy 网络就是按 config.image_keys 建的 encoder。
    reward classifier 用的 config.classifier_keys 不要求上传给 learner。
    """
    if actor_to_learner_image_keys == "all":
        return

    policy_keys = list(getattr(config, "image_keys", []))
    selected = list(actor_to_learner_image_keys or [])

    missing_policy_keys = [k for k in policy_keys if k not in selected]
    if missing_policy_keys:
        raise ValueError(
            "actor_to_learner_image_keys 必须包含所有 config.image_keys。"
            f" missing={missing_policy_keys}, selected={selected}, policy_keys={policy_keys}"
        )

    env_keys = list(getattr(config, "ENV_IMAGE_KEYS", []))
    if env_keys:
        missing_env_keys = [k for k in selected if k not in env_keys]
        if missing_env_keys:
            raise ValueError(
                "actor_to_learner_image_keys 中有 key 不在 ENV_IMAGE_KEYS 里，环境不会采集这些图像。"
                f" missing={missing_env_keys}, selected={selected}, ENV_IMAGE_KEYS={env_keys}"
            )


def get_known_image_keys(config, actor_to_learner_image_keys=None):
    keys = set(DEFAULT_KNOWN_IMAGE_KEYS)

    for attr in ["ENV_IMAGE_KEYS", "DISPLAY_IMAGE_KEYS", "image_keys", "classifier_keys"]:
        value = getattr(config, attr, None)
        if isinstance(value, (list, tuple)):
            keys.update([str(x) for x in value])

    if isinstance(actor_to_learner_image_keys, (list, tuple)):
        keys.update([str(x) for x in actor_to_learner_image_keys])

    return keys


def _get_obs_value_by_key(obs, key):
    """
    支持：
      obs[key]
      obs["images"][key]
    返回值会保持原数组对象，不做不必要的深拷贝。
    """
    if key in obs:
        return obs[key]

    images = obs.get("images", None)
    if isinstance(images, dict) and key in images:
        return images[key]

    raise KeyError(f"obs 中找不到图像 key={key}, obs.keys={list(obs.keys())}")


def prune_observation_for_actor_to_learner(
    obs,
    actor_to_learner_image_keys,
    config,
    *,
    strict=True,
):
    """
    裁剪 observation，只保留：
      1) actor_to_learner_image_keys 指定的图像
      2) 非图像 key，例如 state
      3) ACTOR_TO_LEARNER_EXTRA_OBS_KEYS 里指定的 key

    如果 actor_to_learner_image_keys == "all"，直接返回 obs。
    """
    if obs is None or not isinstance(obs, dict):
        return obs

    if actor_to_learner_image_keys == "all":
        return obs

    image_keys = list(actor_to_learner_image_keys or [])
    known_image_keys = get_known_image_keys(config, image_keys)
    extra_keys = set(ACTOR_TO_LEARNER_EXTRA_OBS_KEYS or [])

    pruned = {}

    # 先放指定要上传的图像 key
    for key in image_keys:
        try:
            pruned[key] = _get_obs_value_by_key(obs, key)
        except KeyError:
            if strict:
                raise
            print_yellow(f"⚠️ actor_to_learner_image_key={key} 不在 obs 中，已跳过。obs.keys={list(obs.keys())}")

    # 再保留非图像 key，例如 state。这样不需要你手动列出所有 proprio key。
    for key, value in obs.items():
        if key == "images":
            continue

        if key in pruned:
            continue

        is_known_image = key in known_image_keys
        looks_like_image = (
            key.endswith("_rgb")
            or key.endswith("_depth")
            or key.endswith("_image")
            or (hasattr(value, "shape") and len(np.asarray(value).shape) >= 3 and str(key).lower() != "state")
        )

        if key in extra_keys or (not is_known_image and not looks_like_image):
            pruned[key] = value

    # 如果原始 obs 是 nested images，但某些非图像 key 在 obs["images"] 外部，这里已经保留。
    return pruned


def prune_transition_for_actor_to_learner(
    transition,
    actor_to_learner_image_keys,
    config,
    *,
    strict=True,
):
    """
    裁剪单条 transition 的 observations / next_observations。
    用于：
      - demo_path 读入 learner 前
      - actor 在线 transition 写 buffer 前
      - checkpoint buffer 读入前
    """
    trans = copy.deepcopy(transition)

    if "observations" in trans:
        trans["observations"] = prune_observation_for_actor_to_learner(
            trans["observations"],
            actor_to_learner_image_keys,
            config,
            strict=strict,
        )

    if "next_observations" in trans:
        trans["next_observations"] = prune_observation_for_actor_to_learner(
            trans["next_observations"],
            actor_to_learner_image_keys,
            config,
            strict=strict,
        )

    return trans


def prune_transition_list_for_actor_to_learner(
    transitions,
    actor_to_learner_image_keys,
    config,
    *,
    source="transitions",
    strict=True,
    print_summary=True,
):
    if actor_to_learner_image_keys == "all":
        if print_summary:
            _log_info("main", f"[obs-prune] source={source}, mode=all, n={len(transitions)}, 不裁剪图像", "yellow")
        return transitions

    clean = [
        prune_transition_for_actor_to_learner(
            t,
            actor_to_learner_image_keys,
            config,
            strict=strict,
        )
        for t in transitions
    ]

    if print_summary:
        keys = []
        if len(clean) > 0 and isinstance(clean[0].get("observations", None), dict):
            keys = list(clean[0]["observations"].keys())
        _log_info(
            "main",
            f"[obs-prune] source={source}, actor_to_learner_image_keys={actor_to_learner_image_keys}, "
            f"n={len(clean)}, stored_obs_keys={keys}",
            "green",
        )

    return clean


def print_observation_keys_summary(transition_or_obs, *, name="obs"):
    obs = transition_or_obs.get("observations", transition_or_obs) if isinstance(transition_or_obs, dict) else transition_or_obs
    if isinstance(obs, dict):
        _log_info("main", f"[obs-summary] {name}: keys={list(obs.keys())}", "green")
        for k, v in obs.items():
            try:
                arr = np.asarray(v)
                _log_info("main", f"[obs-summary]   {k}: shape={arr.shape}, dtype={arr.dtype}", "green")
            except Exception:
                _log_info("main", f"[obs-summary]   {k}: type={type(v)}", "green")



# ==============================================================
# Learner / Actor 共用辅助：从 demo 推断空间与网络样本
# --------------------------------------------------------------
# 【合并后保留】
# 你当前的 learner 与 actor 都已验证：从 demo 推断 obs/action 结构更稳。
# ==============================================================
def infer_space_from_value(x):
    if isinstance(x, dict):
        return spaces.Dict({k: infer_space_from_value(v) for k, v in x.items()})

    arr = np.asarray(x)

    if arr.dtype == np.uint8:
        return spaces.Box(low=0, high=255, shape=arr.shape, dtype=np.uint8)
    elif np.issubdtype(arr.dtype, np.bool_):
        return spaces.Box(low=0, high=1, shape=arr.shape, dtype=np.bool_)
    elif np.issubdtype(arr.dtype, np.integer):
        return spaces.Box(
            low=np.iinfo(arr.dtype).min,
            high=np.iinfo(arr.dtype).max,
            shape=arr.shape,
            dtype=arr.dtype,
        )
    else:
        return spaces.Box(low=-np.inf, high=np.inf, shape=arr.shape, dtype=arr.dtype)


def resolve_demo_paths(paths):
    resolved = []
    for p in paths:
        if os.path.isdir(p):
            resolved.extend(glob.glob(os.path.join(p, "*.pkl")))
        else:
            resolved.extend(glob.glob(p))
    resolved = [p for p in resolved if p.endswith(".pkl")]
    assert len(resolved) > 0, "❌ 没有找到任何 demo .pkl 文件。"
    return resolved


def get_first_valid_transition(paths):
    for path in paths:
        with open(path, "rb") as f:
            transitions = pkl.load(f)

        for transition in transitions:
            if "actions" in transition and "observations" in transition:
                return transition

    raise ValueError("❌ 无法从 demo_path 中找到有效 transition。")


def build_spaces_and_samples_from_demos(paths, config, actor_to_learner_image_keys):
    # 用 demo 推断网络结构时，也先清洗 sample_action，并按 actor_to_learner_image_keys 裁剪 obs。
    sample_transition = sanitize_transition_action_for_storage(
        get_first_valid_transition(paths),
        source="sample_demo_infer",
    )
    sample_transition = prune_transition_for_actor_to_learner(
        sample_transition,
        actor_to_learner_image_keys,
        config,
        strict=FLAGS.actor_to_learner_strict_keys,
    )

    observation_space = infer_space_from_value(sample_transition["observations"])

    # 对 7 维单臂任务，直接给一个明确的 [-1,1] action_space。
    # 不再从 float action 推断出 Box(-inf, inf)，避免后续误用 action_space.low/high。
    sample_action = np.asarray(sample_transition["actions"], dtype=np.float32)
    if sample_action.reshape(-1).shape[0] == 7:
        action_space = spaces.Box(
            low=-1.0,
            high=1.0,
            shape=sample_action.reshape(-1).shape,
            dtype=np.float32,
        )
        sample_action = sample_action.reshape(-1).astype(np.float32)
    else:
        action_space = infer_space_from_value(sample_action)

    sample_obs = sample_transition["observations"]
    print_observation_keys_summary(sample_obs, name="sample_obs_for_agent_and_buffer")
    return observation_space, action_space, sample_obs, sample_action


# ==============================================================
# Actor 逻辑
# --------------------------------------------------------------
# 【合并后说明】
# 1) 保留官方结构：eval / train 两种模式。
# 2) 保留你当前能工作的训练采集逻辑。
# 3) 保留更稳的 timeout_ms=10000。
# 4) wait_for_server 这里采用 True：
#    - learner 已经改为“先起服务、先发初始网络”；
#    - 因此不会再像之前那样死锁；
#    - 同时 actor 在 learner 还没完全 ready 时也不会立即崩掉。
# ==============================================================
def actor(agent, data_store, intvn_data_store, env, sampling_rng, config, trainer_cfg):
    actor_to_learner_image_keys = resolve_actor_to_learner_image_keys(config)
    validate_actor_to_learner_image_keys(config, actor_to_learner_image_keys)
    _log_info(
        "main",
        f"[actor-obs-prune-config] actor_to_learner_image_keys={actor_to_learner_image_keys}. "
        f"这些 key 会用于 policy 输入、replay/demo buffer 存储、actor->learner 传输；"
        f"env 内部仍保留 ENV_IMAGE_KEYS 用于 reward classifier。",
        "green",
    )

    network_debug = {
        "recv_count": 0,
        "applied_count": 0,
        "duplicate_recv_count": 0,
        "last_recv_time": None,
        "last_apply_time": None,
        "last_sig": None,
        "last_applied_sig": None,
        "pending_params": None,
        "pending_sig": None,
        "pending_recv_time": None,
        "warned_missing_broadcast": False,
        "last_update_log_time": None,
    }
    agent_lock = threading.Lock()
    client_rpc_lock = threading.Lock()
    client_stop_event = threading.Event()
    client_force_event = threading.Event()
    client_thread = None

    # ---------------------------------------------------------
    # 纯评估模式
    # ---------------------------------------------------------
    if FLAGS.eval_checkpoint_step:
        success_counter = 0
        time_list = []

        ckpt = checkpoints.restore_checkpoint(
            os.path.abspath(FLAGS.checkpoint_path),
            agent.state,
            step=FLAGS.eval_checkpoint_step,
        )
        agent = agent.replace(state=ckpt)

        print_blue(
            f"[actor-eval] loaded checkpoint step={FLAGS.eval_checkpoint_step}, "
            f"{_format_signature(_tree_debug_signature(ckpt.params if hasattr(ckpt, 'params') else ckpt))}"
        )

        for episode in range(FLAGS.eval_n_trajs):
            obs, _ = env.reset()
            done = False
            start_time = time.time()
            prev_exec_gripper_cmd = 80.0

            while not done:
                sampling_rng, key = jax.random.split(sampling_rng)
                policy_obs = prune_observation_for_actor_to_learner(
                    obs,
                    actor_to_learner_image_keys,
                    config,
                    strict=FLAGS.actor_to_learner_strict_keys,
                )
                policy_actions = agent.sample_actions(
                    observations=jax.device_put(policy_obs),
                    argmax=False,
                    seed=key,
                )
                policy_actions = np.asarray(jax.device_get(policy_actions), dtype=np.float32)

                dbg_exec_actions, prev_exec_gripper_cmd = map_single_arm_exec_action_to_hardware(
                    policy_actions,
                    prev_exec_gripper_cmd,
                )

                next_obs, reward, done, truncated, info = env.step(policy_actions)
                obs = next_obs

                if reward or done or truncated:
                    print(
                        f"[actor-eval-step] ep={episode + 1}, reward={reward}, done={done}, truncated={truncated}, "
                        f"policy_gripper={describe_gripper_three_value(policy_actions[6]) if policy_actions.shape[0] == 7 else 'N/A'}, "
                        f"mapped_hw={dbg_exec_actions[6] if dbg_exec_actions.shape[0] == 7 else 'N/A'}"
                    )

                if done:
                    if reward:
                        dt = time.time() - start_time
                        time_list.append(dt)
                        print_green(f"✅ 第 {episode + 1} 回合成功！耗时: {dt:.2f}s")
                    else:
                        print_yellow(f"❌ 第 {episode + 1} 回合失败。")

                    success_counter += reward
                    print(f"📊 当前成绩: {success_counter}/{episode + 1}")

        print_green(f"🏆 success rate: {success_counter / FLAGS.eval_n_trajs:.2%}")
        if time_list:
            print_green(f"⏱️ average time: {np.mean(time_list):.2f}s")
        return

    # ---------------------------------------------------------
    # 训练采集模式
    # ---------------------------------------------------------
    start_step = (
        int(os.path.basename(natsorted(glob.glob(os.path.join(FLAGS.checkpoint_path, "buffer/*.pkl")))[-1])[12:-4]) + 1
        if FLAGS.checkpoint_path
        and os.path.exists(os.path.join(FLAGS.checkpoint_path, "buffer"))
        and glob.glob(os.path.join(FLAGS.checkpoint_path, "buffer/*.pkl"))
        else 0
    )

    datastore_dict = {
        "actor_env": data_store,
        "actor_env_intvn": intvn_data_store,
    }

    _log_trainer_config(trainer_cfg, "actor")
    if not FLAGS.minimal_logs:
        print_blue(
            f"[actor-client-init] learner_ip={FLAGS.ip}, wait_for_server=True, timeout_ms={FLAGS.request_timeout_ms}, "
            f"start_step={start_step}, random_steps={config.random_steps}, "
            f"background_update={FLAGS.client_update_background}, update_interval_sec={FLAGS.client_update_interval_sec}"
        )

    client = TrainerClient(
        "actor_env",
        FLAGS.ip,
        trainer_cfg,
        data_stores=datastore_dict,
        wait_for_server=True,
        timeout_ms=FLAGS.request_timeout_ms,
    )

    def update_params(params):
        now = time.time()
        since_prev = None if network_debug["last_recv_time"] is None else now - network_debug["last_recv_time"]
        sig = _tree_debug_signature(params)
        with agent_lock:
            same_as_pending = network_debug["pending_sig"] == sig
            same_as_applied = network_debug["last_applied_sig"] == sig
            if same_as_pending or same_as_applied:
                network_debug["duplicate_recv_count"] += 1
                network_debug["last_recv_time"] = now
                network_debug["last_sig"] = sig
                dup_n = network_debug["duplicate_recv_count"]
                if (not FLAGS.minimal_logs) and (dup_n <= 3 or dup_n % 10 == 0):
                    print_blue(
                        f"[actor-network-recv-skip] duplicate_count={dup_n}, "
                        f"same_as={'pending' if same_as_pending else 'applied'}, "
                        f"since_prev={None if since_prev is None else round(since_prev, 3)}, {_format_signature(sig)}"
                    )
                return
            params = jax.tree_util.tree_map(jnp.array, params)
            network_debug["pending_params"] = params
            network_debug["pending_sig"] = sig
            network_debug["pending_recv_time"] = now
        network_debug["recv_count"] += 1
        network_debug["last_recv_time"] = now
        network_debug["last_sig"] = sig
        _log_info(
            "actor_network",
            f"[actor-network-recv] recv_count={network_debug['recv_count']}, since_prev={None if since_prev is None else round(since_prev, 3)}, {_format_signature(sig)}",
            "blue",
        )

    def _apply_pending_params(reason, *, force_print=False):
        nonlocal agent
        with agent_lock:
            pending_params = network_debug["pending_params"]
            pending_sig = network_debug["pending_sig"]
            pending_recv_time = network_debug["pending_recv_time"]
            network_debug["pending_params"] = None
            network_debug["pending_sig"] = None
            network_debug["pending_recv_time"] = None
        if pending_params is None:
            return False
        agent = agent.replace(state=agent.state.replace(params=pending_params))
        now = time.time()
        network_debug["applied_count"] += 1
        network_debug["last_apply_time"] = now
        network_debug["last_applied_sig"] = pending_sig
        if (not FLAGS.minimal_logs and force_print) or network_debug["applied_count"] <= 5:
            lag = None if pending_recv_time is None else round(now - pending_recv_time, 3)
            _log_info(
                "actor_network",
                f"[actor-network-apply] applied_count={network_debug['applied_count']}, reason={reason}, apply_lag={lag}, {_format_signature(pending_sig)}",
                "blue",
            )
        return True

    client.recv_network_callback(update_params)
    if not FLAGS.minimal_logs:
        print_blue("[actor-client-init] recv_network_callback registered")
    if (not FLAGS.minimal_logs) and FLAGS.ip == "localhost" and getattr(trainer_cfg, "broadcast_port", None):
        print_yellow(
            "[actor-broadcast-hint] 你当前使用 localhost。若 actor 通过 SSH 连接远端 learner，"
            f"请确认不仅转发了 req/rep 端口 {trainer_cfg.port_number}，还转发了 broadcast 端口 {trainer_cfg.broadcast_port}。"
        )
        print_yellow(
            f"[actor-broadcast-hint] 示例: {_suggest_ssh_forward_command(trainer_cfg.port_number, trainer_cfg.broadcast_port)}"
        )

    transitions = []
    demo_transitions = []

    def _client_update(reason, *, force_print=False):
        t0 = time.time()
        ok = False
        err = None
        try:
            with client_rpc_lock:
                ok = bool(client.update())
        except Exception as e:
            err = repr(e)
        dt = time.time() - t0
        now = time.time()
        should_log = (not FLAGS.minimal_logs) and (force_print or err or dt > 1.0)
        if not should_log and (not FLAGS.minimal_logs):
            last_log_time = network_debug["last_update_log_time"]
            if last_log_time is None or (now - last_log_time) > 10.0:
                should_log = True
        if should_log:
            network_debug["last_update_log_time"] = now
            print_blue(
                f"[actor-client-update] reason={reason}, ok={ok}, dt={dt:.3f}s, recv_count={network_debug['recv_count']}, "
                f"applied_count={network_debug['applied_count']}, duplicate_recv_count={network_debug['duplicate_recv_count']}, "
                f"last_sig={None if network_debug['last_sig'] is None else _format_signature(network_debug['last_sig'])}, err={err}"
            )
        return ok

    def _client_update_worker():
        # 后台线程负责把队列里的 transition 刷到 learner；
        # 主线程永远继续按当前 agent 发动作，不再被 client.update() 卡住。
        _client_update("background_start", force_print=True)
        while not client_stop_event.is_set():
            triggered = client_force_event.wait(timeout=max(0.05, float(FLAGS.client_update_interval_sec)))
            client_force_event.clear()
            if client_stop_event.is_set():
                break
            reason = "background_force" if triggered else "background_periodic"
            _client_update(reason, force_print=False)

    if FLAGS.client_update_background:
        client_thread = threading.Thread(target=_client_update_worker, daemon=True)
        client_thread.start()
    else:
        _log_info("actor_warning", "[actor-client-update] background disabled; actor 主线程将退化为阻塞式 update。", "yellow")

    obs, _ = env.reset()

    timer = Timer()
    running_return = 0.0
    already_intervened = False
    intervention_count = 0
    intervention_steps = 0
    episode_index = 0

    stable_gripper_state = None
    prev_exec_gripper_cmd = 80.0

    pbar = tqdm.tqdm(range(start_step, config.max_steps), dynamic_ncols=True, desc="actor")
    try:
        for step in pbar:
            timer.tick("total")

            # 若广播线程已经收到了新网络，只在主循环边界原子替换，不阻塞动作输出。
            _apply_pending_params("loop_start", force_print=(step == start_step or step % FLAGS.print_period == 0))

            if (
                network_debug["recv_count"] == 0
                and not network_debug["warned_missing_broadcast"]
                and step >= start_step + max(FLAGS.print_period * 2, 100)
            ):
                network_debug["warned_missing_broadcast"] = True
                _log_info("actor_warning", "[actor-network-warning] actor 已经跑了较长时间，但 recv_count 仍为 0。这通常说明 learner 的参数广播没有到达 actor。", "yellow")
                _log_info(
                    "actor_warning",
                    f"[actor-network-warning] 当前 trainer_config: port={trainer_cfg.port_number}, broadcast_port={getattr(trainer_cfg, 'broadcast_port', None)}, ip={FLAGS.ip}",
                    "yellow",
                )
                if FLAGS.ip == "localhost" and getattr(trainer_cfg, "broadcast_port", None):
                    _log_info(
                        "actor_warning",
                        f"[actor-network-warning] 若你通过 SSH 隧道连接远端 learner，请确认执行了: {_suggest_ssh_forward_command(trainer_cfg.port_number, trainer_cfg.broadcast_port)}",
                        "yellow",
                    )

            # 兼容保留：如果显式关闭后台更新，则退回旧的步进式 update。
            if (not FLAGS.client_update_background) and (
                step == start_step or (FLAGS.client_update_period > 0 and step % FLAGS.client_update_period == 0)
            ):
                _client_update("periodic_step", force_print=(step == start_step or step % FLAGS.print_period == 0))

            with timer.context("sample_actions"):
                if step < config.random_steps:
                    policy_actions = np.asarray(env.action_space.sample(), dtype=np.float32)
                    action_source = "random"
                else:
                    sampling_rng, key = jax.random.split(sampling_rng)
                    policy_obs = prune_observation_for_actor_to_learner(
                        obs,
                        actor_to_learner_image_keys,
                        config,
                        strict=FLAGS.actor_to_learner_strict_keys,
                    )
                    policy_actions = agent.sample_actions(
                        observations=jax.device_put(policy_obs),
                        seed=key,
                        argmax=False,
                    )
                    policy_actions = np.asarray(jax.device_get(policy_actions), dtype=np.float32)
                    action_source = "policy"

            with timer.context("step_env"):
                next_obs, reward, done, truncated, info = env.step(policy_actions)

                if "left" in info:
                    info.pop("left")
                if "right" in info:
                    info.pop("right")

                had_intervene_action = "intervene_action" in info
                stored_actions = policy_actions.copy()

                if had_intervene_action:
                    stored_actions = np.asarray(info.pop("intervene_action"), dtype=np.float32)

                    _, prev_exec_gripper_cmd = map_single_arm_exec_action_to_hardware(
                        stored_actions,
                        prev_exec_gripper_cmd,
                    )

                    intervention_steps += 1
                    if not already_intervened:
                        intervention_count += 1
                    already_intervened = True
                else:
                    already_intervened = False
                
                stored_actions = sanitize_single_arm_action_for_storage(
                    stored_actions,
                    quantize_gripper=False,
                    source="actor_online_before_gripper_rewrite",
                )

                # -------------------------------------------------
                # 核心修改：
                # 在线 transition 的 gripper 维，改成和三值 demos 完全一致。
                # 注意：
                # - stored_actions[:6] 已经显式 clip 到 [-1,1]
                # - rewrite 只负责把 action[6] 改成夹爪事件
                # -------------------------------------------------
                actions, stable_gripper_state = rewrite_single_arm_gripper_action_to_three_value(
                    stored_actions,
                    obs,
                    next_obs,
                    stable_gripper_state,
                )

                # 最终写入 replay/demo buffer 前再清洗一次。
                # 这一步是幂等保险，不会改变已经合法的数据。
                actions = sanitize_single_arm_action_for_storage(
                    actions,
                    quantize_gripper=True,
                    source="actor_online_after_gripper_rewrite",
                )

                running_return += reward

                # 关键：env 内部可以保留三路图像用于 reward classifier，
                # 但写入 replay/demo buffer、上传给 learner 的 observation 只保留 actor_to_learner_image_keys。
                obs_to_store = prune_observation_for_actor_to_learner(
                    obs,
                    actor_to_learner_image_keys,
                    config,
                    strict=FLAGS.actor_to_learner_strict_keys,
                )
                next_obs_to_store = prune_observation_for_actor_to_learner(
                    next_obs,
                    actor_to_learner_image_keys,
                    config,
                    strict=FLAGS.actor_to_learner_strict_keys,
                )

                transition = dict(
                    observations=obs_to_store,
                    actions=actions,
                    next_observations=next_obs_to_store,
                    rewards=reward,
                    masks=1.0 - done,
                    dones=done,
                )
                if "grasp_penalty" in info:
                    transition["grasp_penalty"] = info["grasp_penalty"]

                data_store.insert(transition)
                transitions.append(copy.deepcopy(transition))

                if already_intervened:
                    intvn_data_store.insert(transition)
                    demo_transitions.append(copy.deepcopy(transition))

                obs = next_obs

                if (not FLAGS.minimal_logs) and step % FLAGS.print_period == 0:
                    dbg_exec_actions, _ = map_single_arm_exec_action_to_hardware(
                        policy_actions,
                        prev_exec_gripper_cmd,
                    )
                    since_last_recv = None
                    if network_debug["last_recv_time"] is not None:
                        since_last_recv = round(time.time() - network_debug["last_recv_time"], 3)
                    since_last_apply = None
                    if network_debug["last_apply_time"] is not None:
                        since_last_apply = round(time.time() - network_debug["last_apply_time"], 3)
                    print_blue(
                        f"[actor-step-debug] step={step}, action_source={action_source}, reward={reward}, "
                        f"done={done}, truncated={truncated}, recv_count={network_debug['recv_count']}, "
                        f"applied_count={network_debug['applied_count']}, since_last_recv={since_last_recv}, "
                        f"since_last_apply={since_last_apply}, replay_queue={len(data_store)}, intvn_queue={len(intvn_data_store)}, "
                        f"stored_three_value={describe_gripper_three_value(actions[6]) if actions.shape[0] == 7 else 'N/A'}, "
                        f"policy_raw={describe_gripper_three_value(policy_actions[6]) if policy_actions.shape[0] == 7 else 'N/A'}, "
                        f"mapped_hw={dbg_exec_actions[6] if dbg_exec_actions.shape[0] == 7 else 'N/A'}, "
                        f"had_intervene_action={had_intervene_action}"
                    )

                if done or truncated:
                    if "episode" not in info:
                        info["episode"] = {}
                    info["episode"]["intervention_count"] = intervention_count
                    info["episode"]["intervention_steps"] = intervention_steps

                    ep_debug = _extract_episode_debug_info(info)
                    _log_info(
                        "actor_episode",
                        f"[actor-episode-end] episode={episode_index}, step={step}, return={running_return:.4f}, "
                        f"env_return={ep_debug['return']:.4f}, length={ep_debug['length']}, duration={ep_debug['duration']:.3f}, "
                        f"success={ep_debug['success']}, intervention_count={intervention_count}, intervention_steps={intervention_steps}, "
                        f"recv_count={network_debug['recv_count']}, applied_count={network_debug['applied_count']}",
                        "yellow",
                    )

                    stats = {"environment": info}
                    try:
                        with client_rpc_lock:
                            client.request("send-stats", stats)
                    except Exception as e:
                        _log_info("actor_error", f"[actor-send-stats-error] reason=episode_end, err={e!r}", "red")

                    pbar.set_description(f"last return: {running_return}")
                    running_return = 0.0
                    intervention_count = 0
                    intervention_steps = 0
                    already_intervened = False
                    stable_gripper_state = None
                    prev_exec_gripper_cmd = 80.0

                    client_force_event.set()
                    episode_index += 1
                    obs, _ = env.reset()

            if step > 0 and config.buffer_period > 0 and step % config.buffer_period == 0:
                buffer_path = os.path.join(FLAGS.checkpoint_path, "buffer")
                demo_buffer_path = os.path.join(FLAGS.checkpoint_path, "demo_buffer")
                os.makedirs(buffer_path, exist_ok=True)
                os.makedirs(demo_buffer_path, exist_ok=True)

                with open(os.path.join(buffer_path, f"transitions_{step}.pkl"), "wb") as f:
                    pkl.dump(transitions, f)
                    transitions = []

                with open(os.path.join(demo_buffer_path, f"transitions_{step}.pkl"), "wb") as f:
                    pkl.dump(demo_transitions, f)
                    demo_transitions = []

                if not FLAGS.minimal_logs:
                    print_blue(
                        f"[actor-buffer-save] step={step}, buffer_path={buffer_path}, demo_buffer_path={demo_buffer_path}"
                    )

            timer.tock("total")

            if step % config.log_period == 0:
                stats = {"timer": timer.get_average_times()}
                try:
                    with client_rpc_lock:
                        client.request("send-stats", stats)
                except Exception as e:
                    _log_info("actor_error", f"[actor-send-stats-error] reason=timer, step={step}, err={e!r}", "red")
    finally:
        client_stop_event.set()
        client_force_event.set()
        if client_thread is not None:
            client_thread.join(timeout=1.0)


# ==============================================================
# Learner 逻辑
# --------------------------------------------------------------
# 【合并后说明】
# 1) 保留版本 A 的 latest_checkpoint 判空修复。
# 2) 保留版本 A 的显式 server 线程包装与调试打印。
# 3) 保留“先 publish 初始网络，再等待 replay buffer”的修复。
# ==============================================================
def learner(rng, agent, replay_buffer, demo_buffer, wandb_logger, config, trainer_cfg):
    latest_ckpt = None
    if FLAGS.checkpoint_path and os.path.exists(FLAGS.checkpoint_path):
        latest_ckpt = checkpoints.latest_checkpoint(os.path.abspath(FLAGS.checkpoint_path))

    if latest_ckpt is None:
        start_step = 0
    else:
        start_step = int(os.path.basename(latest_ckpt)[11:]) + 1

    step = start_step
    publish_count = 0

    def stats_callback(req_type: str, payload: dict) -> dict:
        assert req_type == "send-stats", f"Invalid request type: {req_type}"
        if wandb_logger is not None:
            wandb_logger.log(payload, step=step)

        if isinstance(payload, dict) and "environment" in payload:
            ep_debug = _extract_episode_debug_info(payload["environment"])
            _log_info(
                "learner_env",
                f"[learner-env-stats] step={step}, return={ep_debug['return']:.4f}, length={ep_debug['length']}, duration={ep_debug['duration']:.3f}, "
                f"success={ep_debug['success']}, intervention_count={ep_debug['intervention_count']}, intervention_steps={ep_debug['intervention_steps']}",
                "yellow",
            )
        elif isinstance(payload, dict) and "timer" in payload:
            if not FLAGS.minimal_logs:
                print_blue(f"[learner-actor-timer] step={step}, timer={payload['timer']}")
        return {}

    import traceback

    _log_trainer_config(trainer_cfg, "learner")
    server = TrainerServer(trainer_cfg, request_callback=stats_callback)
    server.register_data_store("actor_env", replay_buffer)
    server.register_data_store("actor_env_intvn", demo_buffer)

    def _run_server():
        try:
            if not FLAGS.minimal_logs:
                print_green(
                    f"starting req_rep_server on port {trainer_cfg.port_number} and broadcast_port {getattr(trainer_cfg, 'broadcast_port', 'N/A')}"
                )
            server.req_rep_server.run()
        except Exception as e:
            print_red(f"REQ/REP server crashed: {e!r}")
            traceback.print_exc()
            raise

    server.thread = threading.Thread(target=_run_server, daemon=True)
    server.thread.start()

    time.sleep(1)
    if not FLAGS.minimal_logs:
        print_green(
            f"server thread alive: {server.thread.is_alive()}, replay_buffer={len(replay_buffer)}, demo_buffer={len(demo_buffer)}"
        )

    publish_count += 1
    _publish_network_to_actor(server, agent.state.params, reason="initial_before_warmup", step=start_step)
    if not FLAGS.minimal_logs:
        print_green("sent initial network to actor")

    pbar = tqdm.tqdm(
        total=config.training_starts,
        initial=len(replay_buffer),
        desc="Filling up replay buffer",
        position=0,
        leave=True,
    )
    warmup_last_publish_t = time.time()
    while len(replay_buffer) < config.training_starts:
        pbar.update(len(replay_buffer) - pbar.n)
        if not FLAGS.minimal_logs:
            print_blue(
                f"[learner-buffer-warmup] online={len(replay_buffer)}/{config.training_starts}, demo={len(demo_buffer)}"
            )
        if FLAGS.warmup_publish_period_s > 0 and time.time() - warmup_last_publish_t >= FLAGS.warmup_publish_period_s:
            publish_count += 1
            _publish_network_to_actor(server, agent.state.params, reason="warmup_republish", step=start_step)
            warmup_last_publish_t = time.time()
        time.sleep(1)
    pbar.update(len(replay_buffer) - pbar.n)
    pbar.close()

    publish_count += 1
    _publish_network_to_actor(server, agent.state.params, reason="initial_after_warmup", step=start_step)
    if not FLAGS.minimal_logs:
        print_green("resent initial network to actor after replay buffer warmup")

    replay_iterator = replay_buffer.get_iterator(
        sample_args={
            "batch_size": config.batch_size // 2,
            "pack_obs_and_next_obs": True,
        },
        device=sharding.replicate(),
    )
    demo_iterator = demo_buffer.get_iterator(
        sample_args={
            "batch_size": config.batch_size // 2,
            "pack_obs_and_next_obs": True,
        },
        device=sharding.replicate(),
    )

    timer = Timer()

    if isinstance(agent, SACAgent):
        train_critic_networks_to_update = frozenset({"critic"})
        train_networks_to_update = frozenset({"critic", "actor", "temperature"})
    else:
        train_critic_networks_to_update = frozenset({"critic", "grasp_critic"})
        train_networks_to_update = frozenset({"critic", "grasp_critic", "actor", "temperature"})

    for step in tqdm.tqdm(range(start_step, config.max_steps), dynamic_ncols=True, desc="learner"):
        for _ in range(config.cta_ratio - 1):
            with timer.context("sample_replay_buffer"):
                batch = next(replay_iterator)
                demo_batch = next(demo_iterator)
                batch = concat_batches(batch, demo_batch, axis=0)

            with timer.context("train_critics"):
                agent, critic_info = agent.update(
                    batch,
                    networks_to_update=train_critic_networks_to_update,
                )

        with timer.context("train"):
            batch = next(replay_iterator)
            demo_batch = next(demo_iterator)
            batch = concat_batches(batch, demo_batch, axis=0)
            agent, update_info = agent.update(
                batch,
                networks_to_update=train_networks_to_update,
            )

        if step > 0 and step % config.steps_per_update == 0:
            publish_count += 1
            _publish_network_to_actor(server, agent.state.params, reason="train_periodic_update", step=step)

        if step % FLAGS.print_period == 0:
            printable_update_info = _to_loggable_pytree(update_info)
            critic_loss = printable_update_info.get("critic_loss", printable_update_info.get("critic/critic_loss", "N/A"))
            actor_loss = printable_update_info.get("actor_loss", printable_update_info.get("actor/actor_loss", "N/A"))
            temperature = printable_update_info.get("temperature", printable_update_info.get("alpha", "N/A"))
            _log_info(
                "learner_step",
                f"[learner-step] step={step}, publish_count={publish_count}, replay_buffer={len(replay_buffer)}, demo_buffer={len(demo_buffer)}, "
                f"critic_loss={critic_loss}, actor_loss={actor_loss}, temperature={temperature}",
                "blue",
            )

        if step % config.log_period == 0 and wandb_logger:
            wandb_logger.log(_to_loggable_pytree(update_info), step=step)
            wandb_logger.log({"timer": timer.get_average_times()}, step=step)

        if step > 0 and config.checkpoint_period and step % config.checkpoint_period == 0:
            os.makedirs(FLAGS.checkpoint_path, exist_ok=True)
            _save_checkpoint_host(
                FLAGS.checkpoint_path,
                agent.state,
                step=step,
                keep=100,
            )


# ==============================================================
# 主函数
# ==============================================================
def main(_):
    config = env_config
    assert config.batch_size % num_devices == 0, "Batch size 必须能被设备数整除"

    if FLAGS.learner == FLAGS.actor:
        raise ValueError("❌ 必须且只能指定一个：--learner=True 或 --actor=True")

    rng = jax.random.PRNGKey(FLAGS.seed)
    rng, sampling_rng = jax.random.split(rng)

    print_green(f"JAX backend: {jax.default_backend()}, devices: {jax.devices()}")
    if FLAGS.actor:
        visible_cuda = os.environ.get("CUDA_VISIBLE_DEVICES", "<unset>")
        prealloc = os.environ.get("XLA_PYTHON_CLIENT_PREALLOCATE", "<unset>")
        jax_platforms_env = os.environ.get("JAX_PLATFORMS", "<unset>")
        _log_info(
            "main",
            f"[actor-runtime] default_backend={jax.default_backend()}, local_devices={jax.local_devices()}, "
            f"CUDA_VISIBLE_DEVICES={visible_cuda}, JAX_PLATFORMS={jax_platforms_env}, "
            f"XLA_PYTHON_CLIENT_PREALLOCATE={prealloc}, force_actor_cpu={FLAGS.force_actor_cpu}",
            "blue",
        )
        if FLAGS.actor_expect_gpu and (not FLAGS.force_actor_cpu) and jax.default_backend() != "gpu":
            _log_info(
                "actor_warning",
                "[actor-gpu-warning] actor 当前没有跑在 GPU 上。若你本地 4060 可用，请先确认安装的是 GPU 版 jax/jaxlib、CUDA/cuDNN 版本匹配，并检查 nvidia-smi。",
                "yellow",
            )
    trainer_cfg = _build_trainer_config()
    _log_info(
        "main",
        f"[main-config] learner={FLAGS.learner}, actor={FLAGS.actor}, ip={FLAGS.ip}, checkpoint_path={FLAGS.checkpoint_path}, "
        f"print_period={FLAGS.print_period}, trainer_port={getattr(trainer_cfg, 'port_number', None)}, "
        f"trainer_broadcast_port={getattr(trainer_cfg, 'broadcast_port', None)}, minimal_logs={FLAGS.minimal_logs}",
        "blue",
    )

    # ---------------------------------------------------------
    # 【合并后关键差异】
    # Learner 与 Actor 都先从 demo 推断网络结构。
    # Actor 的真实环境延后到 agent 初始化之后再创建。
    #
    # 这里会按 actor_to_learner_image_keys 裁剪 sample_obs / observation_space。
    # 因此 learner buffer、demo buffer、actor 在线 transition 的 obs 结构保持一致。
    # ---------------------------------------------------------
    actor_to_learner_image_keys = resolve_actor_to_learner_image_keys(config)
    _log_info(
        "main",
        f"[main-actor-to-learner-obs] actor_to_learner_image_keys={actor_to_learner_image_keys}, "
        f"config.image_keys={getattr(config, 'image_keys', None)}, "
        f"config.classifier_keys={getattr(config, 'classifier_keys', None)}, "
        f"ENV_IMAGE_KEYS={getattr(config, 'ENV_IMAGE_KEYS', None)}",
        "green",
    )

    if FLAGS.learner:
        assert FLAGS.demo_path is not None, "❌ Learner 必须通过 --demo_path 传入初始 demo 数据路径"
        demo_paths = resolve_demo_paths(FLAGS.demo_path)
        observation_space, action_space, sample_obs, sample_action = build_spaces_and_samples_from_demos(
            demo_paths,
            config,
            actor_to_learner_image_keys,
        )
        env = None
    else:
        assert FLAGS.demo_path is not None, "❌ Actor 现在也需要通过 --demo_path 提供一份 demo，用于初始化网络结构"
        demo_paths = resolve_demo_paths(FLAGS.demo_path)
        observation_space, action_space, sample_obs, sample_action = build_spaces_and_samples_from_demos(
            demo_paths,
            config,
            actor_to_learner_image_keys,
        )
        env = None

    if not FLAGS.minimal_logs:
        print_blue(
            f"[main-demo-infer] observation_space={observation_space}, action_space={action_space}, "
            f"sample_action_shape={np.asarray(sample_action).shape}"
        )

    rng, sampling_rng = jax.random.split(rng)

    # ---------------------------------------------------------
    # 按 setup_mode 创建对应 SAC agent
    # ---------------------------------------------------------
    if config.setup_mode in ["single-arm-fixed-gripper", "dual-arm-fixed-gripper"]:
        agent: SACAgent = make_sac_pixel_agent(
            seed=FLAGS.seed,
            sample_obs=sample_obs,
            sample_action=sample_action,
            image_keys=config.image_keys,
            encoder_type=config.encoder_type,
            discount=config.discount,
        )
        include_grasp_penalty = False

    elif config.setup_mode == "single-arm-learned-gripper":
        agent: SACAgentHybridSingleArm = make_sac_pixel_agent_hybrid_single_arm(
            seed=FLAGS.seed,
            sample_obs=sample_obs,
            sample_action=sample_action,
            image_keys=config.image_keys,
            encoder_type=config.encoder_type,
            discount=config.discount,
        )
        include_grasp_penalty = True

    elif config.setup_mode == "dual-arm-learned-gripper":
        agent: SACAgentHybridDualArm = make_sac_pixel_agent_hybrid_dual_arm(
            seed=FLAGS.seed,
            sample_obs=sample_obs,
            sample_action=sample_action,
            image_keys=config.image_keys,
            encoder_type=config.encoder_type,
            discount=config.discount,
        )
        include_grasp_penalty = True

    else:
        raise NotImplementedError(f"Unknown setup mode: {config.setup_mode}")

    if not FLAGS.minimal_logs:
        print_blue(f"[main-agent-init] setup_mode={config.setup_mode}, include_grasp_penalty={include_grasp_penalty}")

    # ---------------------------------------------------------
    # 【合并后关键差异】
    # Learner：继续多设备 replicate
    # Actor：只保留单机参数树，不做 replicate
    # ---------------------------------------------------------
    if FLAGS.learner:
        agent = jax.device_put(
            jax.tree_util.tree_map(jnp.array, agent),
            sharding.replicate(),
        )
    else:
        agent = jax.tree_util.tree_map(jnp.array, agent)

    if not FLAGS.minimal_logs:
        print_blue(
            f"[main-agent-device] is_learner={FLAGS.learner}, init_signature={_format_signature(_tree_debug_signature(agent.state.params))}"
        )

    # ---------------------------------------------------------
    # checkpoint 恢复逻辑
    # ---------------------------------------------------------
    if (
        FLAGS.checkpoint_path is not None
        and os.path.exists(FLAGS.checkpoint_path)
        and glob.glob(os.path.join(FLAGS.checkpoint_path, "checkpoint_*"))
    ):
        input("Checkpoint path already exists. Press Enter to resume training.")
        ckpt = checkpoints.restore_checkpoint(
            os.path.abspath(FLAGS.checkpoint_path),
            agent.state,
        )

        if FLAGS.learner:
            ckpt = jax.device_put(
                jax.tree_util.tree_map(jnp.array, ckpt),
                sharding.replicate(),
            )
        else:
            ckpt = jax.tree_util.tree_map(jnp.array, ckpt)

        agent = agent.replace(state=ckpt)
        _log_info(
            "checkpoint",
            f"[main-checkpoint-restore] signature={_format_signature(_tree_debug_signature(ckpt.params if hasattr(ckpt, 'params') else ckpt))}",
            "blue",
        )

        latest_ckpt = checkpoints.latest_checkpoint(os.path.abspath(FLAGS.checkpoint_path))
        if latest_ckpt:
            ckpt_number = os.path.basename(latest_ckpt)[11:]
            _log_info("checkpoint", f"Loaded previous checkpoint at step {ckpt_number}.", "green")

    # ---------------------------------------------------------
    # Learner 分支
    # ---------------------------------------------------------
    if FLAGS.learner:
        sampling_rng = jax.device_put(sampling_rng, device=sharding.replicate())

        replay_buffer = MemoryEfficientReplayBufferDataStore(
            observation_space,
            action_space,
            capacity=config.replay_buffer_capacity,
            image_keys=config.image_keys,
            include_grasp_penalty=include_grasp_penalty,
        )
        demo_buffer = MemoryEfficientReplayBufferDataStore(
            observation_space,
            action_space,
            capacity=config.replay_buffer_capacity,
            image_keys=config.image_keys,
            include_grasp_penalty=include_grasp_penalty,
        )

        wandb_logger = make_wandb_logger(
            project="hil-serl",
            description=FLAGS.exp_name,
            debug=FLAGS.debug,
        )

        demo_paths = resolve_demo_paths(FLAGS.demo_path)
        for path in demo_paths:
            with open(path, "rb") as f:
                transitions = pkl.load(f)

            transitions = sanitize_transition_list_for_storage(
                transitions,
                source=f"learner_demo_path:{os.path.basename(path)}",
                print_summary=True,
            )
            transitions = prune_transition_list_for_actor_to_learner(
                transitions,
                actor_to_learner_image_keys,
                config,
                source=f"learner_demo_path:{os.path.basename(path)}",
                strict=FLAGS.actor_to_learner_strict_keys,
                print_summary=True,
            )
            print_action_sanitize_summary(transitions, name=f"demo_path:{os.path.basename(path)}")
            if transitions:
                print_observation_keys_summary(transitions[0], name=f"demo_path_sample:{os.path.basename(path)}")

            for transition in transitions:
                if "infos" in transition and "grasp_penalty" in transition["infos"]:
                    transition["grasp_penalty"] = transition["infos"]["grasp_penalty"]
                demo_buffer.insert(transition)

        if not FLAGS.minimal_logs:
            print_green(f"demo buffer size: {len(demo_buffer)}")
            print_green(f"online buffer size: {len(replay_buffer)}")

        if FLAGS.checkpoint_path is not None and os.path.exists(os.path.join(FLAGS.checkpoint_path, "buffer")):
            for file in glob.glob(os.path.join(FLAGS.checkpoint_path, "buffer/*.pkl")):
                with open(file, "rb") as f:
                    transitions = pkl.load(f)

                transitions = sanitize_transition_list_for_storage(
                    transitions,
                    source=f"checkpoint_buffer:{os.path.basename(file)}",
                    print_summary=True,
                )
                transitions = prune_transition_list_for_actor_to_learner(
                    transitions,
                    actor_to_learner_image_keys,
                    config,
                    source=f"checkpoint_buffer:{os.path.basename(file)}",
                    strict=FLAGS.actor_to_learner_strict_keys,
                    print_summary=True,
                )

                for transition in transitions:
                    replay_buffer.insert(transition)
            if not FLAGS.minimal_logs:
                print_green(f"Loaded previous buffer data. Replay buffer size: {len(replay_buffer)}")

        if FLAGS.checkpoint_path is not None and os.path.exists(os.path.join(FLAGS.checkpoint_path, "demo_buffer")):
            for file in glob.glob(os.path.join(FLAGS.checkpoint_path, "demo_buffer/*.pkl")):
                with open(file, "rb") as f:
                    transitions = pkl.load(f)

                transitions = sanitize_transition_list_for_storage(
                    transitions,
                    source=f"checkpoint_demo_buffer:{os.path.basename(file)}",
                    print_summary=True,
                )
                transitions = prune_transition_list_for_actor_to_learner(
                    transitions,
                    actor_to_learner_image_keys,
                    config,
                    source=f"checkpoint_demo_buffer:{os.path.basename(file)}",
                    strict=FLAGS.actor_to_learner_strict_keys,
                    print_summary=True,
                )

                for transition in transitions:
                    demo_buffer.insert(transition)
            if not FLAGS.minimal_logs:
                print_green(f"Loaded previous demo buffer data. Demo buffer size: {len(demo_buffer)}")

        _log_info("main", "[main] starting learner loop", "green")
        learner(
            sampling_rng,
            agent,
            replay_buffer,
            demo_buffer=demo_buffer,
            wandb_logger=wandb_logger,
            config=config,
            trainer_cfg=trainer_cfg,
        )

    # ---------------------------------------------------------
    # Actor 分支
    # ---------------------------------------------------------
    else:
        # Actor 只用单设备 RNG
        sampling_rng = jax.device_put(sampling_rng)

        # 训练 Actor：需要 VR；评估 Actor：不要 VR
        use_vr = False if FLAGS.eval_checkpoint_step > 0 else True

        # -----------------------------------------------------
        # 【合并后关键差异】
        # 真实环境延后到 agent 初始化之后再创建。
        # 这对你当前本地 actor 更稳。
        # classifier=True：保留你当前已验证能工作的奖励分类器路径。
        # -----------------------------------------------------
        env = env_config.get_environment(
            fake_env=False,
            save_video=FLAGS.save_video if FLAGS.eval_checkpoint_step > 0 else False,
            classifier=True,
            use_vr=use_vr,
        )
        env = RecordEpisodeStatistics(env)

        data_store = QueuedDataStore(50000)
        intvn_data_store = QueuedDataStore(50000)

        _log_info("main", "[main] starting actor loop", "green")
        actor(
            agent,
            data_store,
            intvn_data_store,
            env,
            sampling_rng,
            config,
            trainer_cfg=trainer_cfg,
        )


if __name__ == "__main__":
    app.run(main)




# import os
# import sys
# import glob
# import json
# import pickle as pkl
# import functools
# from typing import Dict, List, Any

# PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
# SERL_LAUNCHER_ROOT = os.path.join(PROJECT_ROOT, "serl_launcher")

# if PROJECT_ROOT not in sys.path:
#     sys.path.insert(0, PROJECT_ROOT)
# if SERL_LAUNCHER_ROOT not in sys.path:
#     sys.path.insert(0, SERL_LAUNCHER_ROOT)

# import jax
# import jax.numpy as jnp
# import jax.lax as lax
# import flax.linen as nn
# from flax import jax_utils
# from flax.training import checkpoints
# import numpy as np
# import optax
# from tqdm import tqdm
# from absl import app, flags
# from gymnasium import spaces

# from serl_launcher.data.data_store import ReplayBuffer
# from serl_launcher.utils.train_utils import concat_batches
# from serl_launcher.vision.data_augmentations import batched_random_crop
# from serl_launcher.networks.reward_classifier import create_classifier

# from examples.galaxea_task.mappings import CONFIG_MAPPING


# FLAGS = flags.FLAGS

# flags.DEFINE_string(
#     "exp_name",
#     None,
#     "Name of experiment corresponding to folder.",
# )

# flags.DEFINE_integer(
#     "num_epochs",
#     150,
#     "Number of training epochs.",
# )

# flags.DEFINE_integer(
#     "batch_size",
#     256,
#     "Global batch size across all GPUs.",
# )

# flags.DEFINE_string(
#     "classifier_keys",
#     None,
#     (
#         "Comma-separated image keys for reward classifier, e.g. "
#         "'head_rgb,right_wrist_rgb'. "
#         "If None, use config.classifier_keys."
#     ),
# )

# flags.DEFINE_string(
#     "data_dir",
#     "classifier_data_single",
#     "Directory containing success/failure classifier pkl files.",
# )

# flags.DEFINE_string(
#     "ckpt_dir",
#     "classifier_ckpt_single",
#     "Directory to save classifier checkpoint.",
# )

# flags.DEFINE_boolean(
#     "filter_by_exp_name",
#     True,
#     "Only load classifier data files whose filename starts with exp_name.",
# )


# def parse_classifier_keys(config) -> List[str]:
#     if FLAGS.classifier_keys is None or FLAGS.classifier_keys.strip() == "":
#         keys = list(config.classifier_keys)
#     else:
#         raw = FLAGS.classifier_keys.replace(" ", "")
#         keys = [k for k in raw.split(",") if k]

#     if len(keys) == 0:
#         raise ValueError("classifier_keys 不能为空")

#     return keys


# def infer_space_from_value(x):
#     """递归从样本值推断 gymnasium space。"""
#     if isinstance(x, dict):
#         return spaces.Dict({k: infer_space_from_value(v) for k, v in x.items()})

#     arr = np.asarray(x)

#     if arr.dtype == np.uint8:
#         return spaces.Box(low=0, high=255, shape=arr.shape, dtype=np.uint8)
#     elif np.issubdtype(arr.dtype, np.bool_):
#         return spaces.Box(low=0, high=1, shape=arr.shape, dtype=np.bool_)
#     elif np.issubdtype(arr.dtype, np.integer):
#         return spaces.Box(
#             low=np.iinfo(arr.dtype).min,
#             high=np.iinfo(arr.dtype).max,
#             shape=arr.shape,
#             dtype=arr.dtype,
#         )
#     else:
#         return spaces.Box(low=-np.inf, high=np.inf, shape=arr.shape, dtype=arr.dtype)


# def get_obs_image(obs: Dict[str, Any], key: str):
#     """
#     支持两种格式：
#     1. obs[key]
#     2. obs["images"][key]
#     """
#     if key in obs:
#         return obs[key]

#     if "images" in obs and isinstance(obs["images"], dict) and key in obs["images"]:
#         return obs["images"][key]

#     raise KeyError(
#         f"observation 中找不到 classifier key='{key}'。"
#         f"obs keys={list(obs.keys())}"
#     )


# def prune_observation_for_classifier(obs: Dict[str, Any], classifier_keys: List[str]):
#     """
#     只保留 classifier 需要的相机 key。
#     这样可以做到：
#     - 原始数据录了三路
#     - classifier 训练只用其中一路/两路/三路
#     """
#     if not isinstance(obs, dict):
#         raise TypeError(f"observation 应该是 dict，但得到 {type(obs)}")

#     new_obs = {}
#     for key in classifier_keys:
#         new_obs[key] = get_obs_image(obs, key)

#     return new_obs


# def prune_transition_for_classifier(trans: Dict[str, Any], classifier_keys: List[str]):
#     trans = dict(trans)

#     if "observations" not in trans:
#         raise KeyError(f"transition 缺少 observations，keys={list(trans.keys())}")

#     trans["observations"] = prune_observation_for_classifier(
#         trans["observations"],
#         classifier_keys,
#     )

#     if "next_observations" in trans and isinstance(trans["next_observations"], dict):
#         try:
#             trans["next_observations"] = prune_observation_for_classifier(
#                 trans["next_observations"],
#                 classifier_keys,
#             )
#         except Exception:
#             # classifier 训练只需要 observations，next_observations 不强制要求
#             trans.pop("next_observations", None)

#     return trans


# def find_classifier_data_files():
#     data_root = os.path.join(os.getcwd(), FLAGS.data_dir)

#     if FLAGS.filter_by_exp_name:
#         success_paths = glob.glob(
#             os.path.join(data_root, f"{FLAGS.exp_name}*success*.pkl")
#         )
#         failure_paths = glob.glob(
#             os.path.join(data_root, f"{FLAGS.exp_name}*failure*.pkl")
#         )
#     else:
#         success_paths = glob.glob(os.path.join(data_root, "*success*.pkl"))
#         failure_paths = glob.glob(os.path.join(data_root, "*failure*.pkl"))

#     success_paths = sorted(success_paths)
#     failure_paths = sorted(failure_paths)

#     if len(success_paths) == 0:
#         raise FileNotFoundError(
#             f"没有找到 success pkl。data_root={data_root}, "
#             f"filter_by_exp_name={FLAGS.filter_by_exp_name}, exp_name={FLAGS.exp_name}"
#         )

#     if len(failure_paths) == 0:
#         raise FileNotFoundError(
#             f"没有找到 failure pkl。data_root={data_root}, "
#             f"filter_by_exp_name={FLAGS.filter_by_exp_name}, exp_name={FLAGS.exp_name}"
#         )

#     return success_paths, failure_paths


# def load_pkl_list(path: str):
#     with open(path, "rb") as f:
#         data = pkl.load(f)

#     if not isinstance(data, list):
#         raise TypeError(f"{path} 不是 list 格式，实际类型={type(data)}")

#     return data


# def find_first_valid_transition(paths: List[str], classifier_keys: List[str]):
#     for path in paths:
#         data = load_pkl_list(path)
#         for trans in data:
#             if not isinstance(trans, dict):
#                 continue
#             if "observations" not in trans or "actions" not in trans:
#                 continue

#             try:
#                 pruned = prune_transition_for_classifier(trans, classifier_keys)
#                 return pruned
#             except Exception:
#                 continue

#     raise ValueError(
#         f"无法从数据里找到包含 classifier_keys={classifier_keys} 的 transition"
#     )


# def build_spaces_from_dataset(
#     success_paths: List[str],
#     failure_paths: List[str],
#     classifier_keys: List[str],
# ):
#     all_paths = list(success_paths) + list(failure_paths)

#     sample_transition = find_first_valid_transition(all_paths, classifier_keys)

#     observation_space = infer_space_from_value(sample_transition["observations"])
#     action_space = infer_space_from_value(sample_transition["actions"])

#     return observation_space, action_space, sample_transition


# def shard_batch(batch, num_devices: int):
#     """把全局 batch reshape 成 [n_devices, per_device_batch, ...]。"""
#     def _shard(x):
#         x = np.asarray(x)
#         if x.shape[0] % num_devices != 0:
#             raise ValueError(
#                 f"Batch 第一维 {x.shape[0]} 不能被设备数 {num_devices} 整除"
#             )
#         return x.reshape((num_devices, x.shape[0] // num_devices) + x.shape[1:])

#     return jax.tree_util.tree_map(_shard, batch)


# def tree_to_host_numpy(tree):
#     """把 pytree 里的 jax.Array 全部转成 host numpy，便于保存 checkpoint。"""
#     return jax.tree_util.tree_map(
#         lambda x: np.asarray(jax.device_get(x))
#         if isinstance(x, (jax.Array, jnp.ndarray))
#         else x,
#         tree,
#     )


# def insert_classifier_data(
#     buffer: ReplayBuffer,
#     paths: List[str],
#     label: int,
#     classifier_keys: List[str],
# ):
#     inserted = 0
#     skipped = 0

#     for path in paths:
#         data = load_pkl_list(path)

#         for trans in data:
#             try:
#                 trans = prune_transition_for_classifier(trans, classifier_keys)
#             except Exception as e:
#                 skipped += 1
#                 if skipped <= 5:
#                     print(f"⚠️ 跳过 transition: path={path}, err={repr(e)}")
#                 continue

#             trans = dict(trans)
#             trans["labels"] = label

#             if "actions" not in trans:
#                 trans["actions"] = np.zeros((1,), dtype=np.float32)
#             else:
#                 trans["actions"] = np.zeros_like(
#                     np.asarray(trans["actions"]),
#                     dtype=np.float32,
#                 )

#             buffer.insert(trans)
#             inserted += 1

#     return inserted, skipped


# def batched_random_crop_auto(img, crop_key, padding=4):
#     """
#     兼容两种图像 batch：
#     1. [B, H, W, C]       -> num_batch_dims=1
#     2. [B, 1, H, W, C]    -> num_batch_dims=2

#     pmap 后每张卡上的 img 通常是：
#     - sample 图像 shape=(1,H,W,C) 时：img=[local_B,1,H,W,C]
#     - sample 图像 shape=(H,W,C) 时：img=[local_B,H,W,C]
#     """
#     ndim = len(img.shape)

#     if ndim == 5:
#         num_batch_dims = 2
#     elif ndim == 4:
#         num_batch_dims = 1
#     else:
#         raise ValueError(
#             f"图像维度异常，key 对应 img.shape={img.shape}，"
#             f"期望 [B,H,W,C] 或 [B,1,H,W,C]"
#         )

#     return batched_random_crop(
#         img,
#         crop_key,
#         padding=padding,
#         num_batch_dims=num_batch_dims,
#     )


# def main(_):
#     assert FLAGS.exp_name in CONFIG_MAPPING, "Experiment folder not found."
#     config = CONFIG_MAPPING[FLAGS.exp_name]()

#     classifier_keys = parse_classifier_keys(config)

#     num_devices = jax.local_device_count()
#     devices = jax.local_devices()

#     if FLAGS.batch_size % num_devices != 0:
#         raise ValueError(
#             f"FLAGS.batch_size={FLAGS.batch_size} 必须能被设备数 num_devices={num_devices} 整除"
#         )

#     print("=" * 100)
#     print("Reward Classifier Training")
#     print("=" * 100)
#     print(f"exp_name             : {FLAGS.exp_name}")
#     print(f"data_dir             : {os.path.abspath(FLAGS.data_dir)}")
#     print(f"ckpt_dir             : {os.path.abspath(FLAGS.ckpt_dir)}")
#     print(f"classifier_keys      : {classifier_keys}")
#     print(f"config.image_keys    : {getattr(config, 'image_keys', None)}")
#     print(f"config.classifier_keys(default): {getattr(config, 'classifier_keys', None)}")
#     print(f"Using {num_devices} local devices: {devices}")
#     print(f"Global batch size    : {FLAGS.batch_size}")
#     print(f"Per-device batch size: {FLAGS.batch_size // num_devices}")
#     print("=" * 100)

#     success_paths, failure_paths = find_classifier_data_files()

#     print("\nSuccess files:")
#     for p in success_paths:
#         print(f"  {p}")

#     print("\nFailure files:")
#     for p in failure_paths:
#         print(f"  {p}")

#     observation_space, action_space, sample_transition = build_spaces_from_dataset(
#         success_paths,
#         failure_paths,
#         classifier_keys,
#     )

#     print("\nObservation space used by classifier:")
#     print(observation_space)
#     print("\nAction space:")
#     print(action_space)

#     # -----------------------------
#     # Positive buffer
#     # -----------------------------
#     pos_buffer = ReplayBuffer(
#         observation_space,
#         action_space,
#         capacity=20000,
#         include_label=True,
#     )

#     pos_inserted, pos_skipped = insert_classifier_data(
#         pos_buffer,
#         success_paths,
#         label=1,
#         classifier_keys=classifier_keys,
#     )

#     pos_iterator = pos_buffer.get_iterator(
#         sample_args={"batch_size": FLAGS.batch_size // 2},
#     )

#     # -----------------------------
#     # Negative buffer
#     # -----------------------------
#     neg_buffer = ReplayBuffer(
#         observation_space,
#         action_space,
#         capacity=50000,
#         include_label=True,
#     )

#     neg_inserted, neg_skipped = insert_classifier_data(
#         neg_buffer,
#         failure_paths,
#         label=0,
#         classifier_keys=classifier_keys,
#     )

#     neg_iterator = neg_buffer.get_iterator(
#         sample_args={"batch_size": FLAGS.batch_size // 2},
#     )

#     print("\nDataset summary:")
#     print(f"success inserted: {pos_inserted}, skipped: {pos_skipped}")
#     print(f"failure inserted: {neg_inserted}, skipped: {neg_skipped}")
#     print(f"success buffer size: {len(pos_buffer)}")
#     print(f"failed buffer size : {len(neg_buffer)}")

#     if len(pos_buffer) == 0:
#         raise ValueError("success buffer 为空，无法训练 classifier")
#     if len(neg_buffer) == 0:
#         raise ValueError("failure buffer 为空，无法训练 classifier")

#     rng = jax.random.PRNGKey(0)
#     rng, init_key = jax.random.split(rng)

#     # 用一组未分片的 sample 初始化 classifier
#     pos_sample = next(pos_iterator)
#     neg_sample = next(neg_iterator)
#     sample = concat_batches(pos_sample, neg_sample, axis=0)

#     print("\nClassifier sample observation keys:")
#     print(list(sample["observations"].keys()))
#     for k in classifier_keys:
#         print(f"  {k}: shape={np.asarray(sample['observations'][k]).shape}")

#     classifier = create_classifier(
#         init_key,
#         sample["observations"],
#         classifier_keys,
#     )

#     # 复制到多 GPU
#     classifier = jax_utils.replicate(classifier)

#     def data_augmentation_fn(rng, observations):
#         for pixel_key in classifier_keys:
#             rng, crop_key = jax.random.split(rng)

#             observations = observations.copy(
#                 add_or_replace={
#                     pixel_key: batched_random_crop_auto(
#                         observations[pixel_key],
#                         crop_key,
#                         padding=4,
#                     )
#                 }
#             )

#         return observations

#     @functools.partial(jax.pmap, axis_name="devices")
#     def train_step(state, batch, aug_key, dropout_key):
#         obs = data_augmentation_fn(aug_key, batch["observations"])
#         batch = batch.copy(add_or_replace={"observations": obs})

#         def loss_fn(params):
#             logits = state.apply_fn(
#                 {"params": params},
#                 batch["observations"],
#                 rngs={"dropout": dropout_key},
#                 train=True,
#             )

#             loss = optax.sigmoid_binary_cross_entropy(
#                 logits,
#                 batch["labels"],
#             ).mean()

#             return loss, logits

#         (loss, logits), grads = jax.value_and_grad(
#             loss_fn,
#             has_aux=True,
#         )(state.params)

#         grads = lax.pmean(grads, axis_name="devices")
#         loss = lax.pmean(loss, axis_name="devices")

#         preds = nn.sigmoid(logits) >= 0.5
#         acc = jnp.mean(preds == batch["labels"])
#         acc = lax.pmean(acc, axis_name="devices")

#         new_state = state.apply_gradients(grads=grads)

#         return new_state, loss, acc

#     for epoch in tqdm(range(FLAGS.num_epochs)):
#         pos_sample = next(pos_iterator)
#         neg_sample = next(neg_iterator)
#         batch = concat_batches(pos_sample, neg_sample, axis=0)

#         labels = np.asarray(batch["labels"], dtype=np.float32)[..., None]
#         batch = batch.copy(add_or_replace={"labels": labels})

#         batch = shard_batch(batch, num_devices)

#         rng, aug_master_key = jax.random.split(rng)
#         rng, dropout_master_key = jax.random.split(rng)

#         aug_keys = jax.random.split(aug_master_key, num_devices)
#         dropout_keys = jax.random.split(dropout_master_key, num_devices)

#         classifier, train_loss, train_accuracy = train_step(
#             classifier,
#             batch,
#             aug_keys,
#             dropout_keys,
#         )

#         train_loss_scalar = float(jax.device_get(train_loss[0]))
#         train_acc_scalar = float(jax.device_get(train_accuracy[0]))

#         print(
#             f"Epoch: {epoch + 1}, "
#             f"Train Loss: {train_loss_scalar:.4f}, "
#             f"Train Accuracy: {train_acc_scalar:.4f}"
#         )

#     # 保存前 unreplicate，再转 host numpy
#     classifier_to_save = jax_utils.unreplicate(classifier)
#     classifier_to_save = tree_to_host_numpy(classifier_to_save)

#     save_dir = os.path.join(os.getcwd(), FLAGS.ckpt_dir)
#     os.makedirs(save_dir, exist_ok=True)

#     checkpoints.save_checkpoint(
#         save_dir,
#         classifier_to_save,
#         step=FLAGS.num_epochs,
#         overwrite=True,
#     )

#     metadata = {
#         "exp_name": FLAGS.exp_name,
#         "classifier_keys": classifier_keys,
#         "num_epochs": FLAGS.num_epochs,
#         "batch_size": FLAGS.batch_size,
#         "success_files": success_paths,
#         "failure_files": failure_paths,
#         "success_inserted": pos_inserted,
#         "failure_inserted": neg_inserted,
#         "success_skipped": pos_skipped,
#         "failure_skipped": neg_skipped,
#     }

#     metadata_path = os.path.join(save_dir, "classifier_metadata.json")
#     with open(metadata_path, "w") as f:
#         json.dump(metadata, f, indent=2)

#     print("\n" + "=" * 100)
#     print("✅ classifier checkpoint 已保存")
#     print("=" * 100)
#     print(f"checkpoint dir : {save_dir}")
#     print(f"metadata path  : {metadata_path}")
#     print(f"classifier_keys: {classifier_keys}")
#     print("\nRLPD 中必须使用同一组 classifier_keys 加载这个 ckpt。")
#     print("但 RLPD policy 的 image_keys 可以和 classifier_keys 不一样。")
#     print("=" * 100)


# if __name__ == "__main__":
#     app.run(main)

